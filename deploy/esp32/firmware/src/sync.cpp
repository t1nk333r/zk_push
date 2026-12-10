// Reads records by index: the device appends records, so everything after the last sent index is
// new, including punches stamped after the device clock was moved back. A fingerprint of the last
// sent record detects a cleared or rewritten log, in which case the pull starts again from record
// 0 (the site ignores punches it already has).
#include "sync.h"

#include <Arduino.h>
#include <Preferences.h>
#include <WiFiClient.h>
#include <string.h>

#include "settings.h"
#include "site.h"
#include "zk_device.h"

using namespace zk;

static constexpr size_t BODY_MAX = 8192;  // one POST
static constexpr size_t READ_RECORDS = 100;
// How far back to look for the last sent record when it is no longer at its index (a full log
// that deletes its oldest records shifts everything down).
static constexpr uint32_t SCAN_BACK = 1000;

namespace {

struct Progress {
	uint32_t next = 0;  // index of the first record not yet sent
	uint32_t fp_time = 0;  // fingerprint of record next - 1
	char fp_pin[PIN_MAX + 1] = "";

	// Progress belongs to one site: after the board is pointed at another, everything since the
	// settings' date is sent again (the site ignores punches it already has). Returns false then.
	bool load() {
		Preferences p;
		p.begin("zkpull", true);
		const bool same_site = p.getString("site", "") == settings.site_url;
		if (same_site) {
			next = p.getUInt("next", 0);
			fp_time = p.getUInt("fp_time", 0);
			p.getString("fp_pin", fp_pin, sizeof fp_pin);
		}
		p.end();
		return same_site;
	}

	bool save() const {
		Preferences p;
		if (!p.begin("zkpull", false)) return false;
		// The site last: cut off midway, a new site with the old position would skip the punches the
		// old site already had; the old site with a new position only sends some again.
		const bool ok = p.putUInt("next", next) && p.putUInt("fp_time", fp_time) &&
			p.putString("fp_pin", fp_pin) == strlen(fp_pin) &&
			p.putString("site", settings.site_url) == settings.site_url.length();
		p.end();
		return ok;
	}

	void set(uint32_t index_after, const Record& r) {
		next = index_after;
		fp_time = r.time;
		strncpy(fp_pin, r.pin, sizeof fp_pin);
	}

	bool matches(const Record& r) const { return r.time == fp_time && strcmp(r.pin, fp_pin) == 0; }
};

// ATTLOG lines waiting to be posted, and the progress they represent once accepted.
struct Batch {
	char body[BODY_MAX];
	size_t len = 0;
	size_t lines = 0;
	Progress pending;
};

}  // namespace

static Batch batch;
static bool site_unreachable;  // a request to the site failed below HTTP (DNS, TCP, TLS, timeout)
static uint8_t chunk[READ_RECORDS * RECORD_SIZE];

static bool flush(const char* serial, Progress& saved) {
	if (batch.len) {
		const int status = site_post(serial, "ATTLOG", batch.body, batch.len);
		if (status != 200) {
			if (status < 0) site_unreachable = true;
			Serial.printf("sync: upload rejected (%d), retrying next run\n", status);
			return false;
		}
		Serial.printf("sync: sent %u punch(es)\n", unsigned(batch.lines));
	}
	if (batch.pending.next != saved.next) {
		saved = batch.pending;
		if (!saved.save()) {
			// Sent but not remembered: the next run sends these again (the site ignores them).
			Serial.println("sync: could not save progress to flash");
			return false;
		}
	}
	batch.len = batch.lines = 0;
	return true;
}

// Finds the last sent record: normally at saved.next - 1; if the device dropped old records it has
// moved down, so look back up to SCAN_BACK records. Otherwise start again from record 0.
static bool locate(ZkDevice& dev, Progress& saved, uint32_t records) {
	uint32_t top = min(saved.next, records);  // search records [bottom, top)
	const uint32_t bottom = top > SCAN_BACK ? top - SCAN_BACK : 0;
	while (top > bottom) {
		const uint32_t n = min<uint32_t>(READ_RECORDS, top - bottom);
		if (!dev.read_records(top - n, n, chunk)) return false;
		for (uint32_t k = n; k-- > 0;) {
			Record r;
			parse_record(chunk + k * RECORD_SIZE, r);  // compare even an empty pin: it was stored that way
			if (saved.matches(r)) {
				const uint32_t found = top - n + k + 1;
				if (found != saved.next) {
					Serial.printf("sync: the device dropped %u old record(s)\n", unsigned(saved.next - found));
					saved.next = found;
					if (!saved.save()) Serial.println("sync: could not save progress to flash");
				}
				return true;
			}
		}
		top -= n;
	}
	Serial.println("sync: the device log was cleared or rewritten, starting from record 0");
	saved = Progress();
	if (!saved.save()) Serial.println("sync: could not save progress to flash");
	return true;
}

static bool sync_records(ZkDevice& dev, const char* serial, uint32_t records) {
	Progress saved;
	if (!saved.load()) {
		Serial.println("sync: new site address, starting from record 0");
		if (!saved.save()) Serial.println("sync: could not save progress to flash");
	}
	const uint32_t since = settings.since;

	if (saved.next > 0 && !locate(dev, saved, records)) return false;

	batch.pending = saved;
	batch.len = batch.lines = 0;
	for (uint32_t i = saved.next; i < records;) {
		const uint32_t n = min<uint32_t>(READ_RECORDS, records - i);
		if (!dev.read_records(i, n, chunk)) return false;
		for (uint32_t k = 0; k < n; k++) {
			Record r;
			const bool valid = parse_record(chunk + k * RECORD_SIZE, r);
			if (valid && r.time >= since) {
				char line[80];
				const size_t len = format_attlog_line(r, line, sizeof line);  // 0: impossible date
				if (len) {
					if (batch.len + len > BODY_MAX && !flush(serial, saved)) return false;
					memcpy(batch.body + batch.len, line, len);
					batch.len += len;
					batch.lines++;
				}
			}
			batch.pending.set(i + k + 1, r);  // skipped records are never sent, so they count as done
		}
		i += n;
	}
	return flush(serial, saved);
}

// The device's users, as OPERLOG USER lines, so the site shows the names typed on the device next to
// each user id. Sent on the first run after boot, when the user count changes, and otherwise every
// USER_SYNC_RUNS runs (a rename keeps the count); the site only stores changes.
static constexpr uint32_t USER_SYNC_RUNS = 30;
static uint32_t synced_users = UINT32_MAX;  // user count last sent; UINT32_MAX: not yet since boot
static uint32_t runs_since_users = 0;

static bool post_users(const char* serial) {
	if (!batch.len) return true;
	const int status = site_post(serial, "OPERLOG", batch.body, batch.len);
	if (status != 200) {
		if (status < 0) site_unreachable = true;
		Serial.printf("sync: user list rejected (%d)\n", status);
		return false;
	}
	batch.len = batch.lines = 0;
	return true;
}

static bool sync_users(ZkDevice& dev, const char* serial, uint32_t users) {
	uint32_t size = 0;
	if (!dev.prepare_users(size)) return false;
	bool ok = size >= 4 && (size - 4) % USER_RECORD_SIZE == 0 && (size - 4) / USER_RECORD_SIZE == users;
	if (!ok) Serial.printf("sync: unsupported user list (%u bytes for %u users)\n", unsigned(size), unsigned(users));
	batch.len = batch.lines = 0;
	constexpr uint32_t per_read = sizeof chunk / USER_RECORD_SIZE;
	for (uint32_t i = 0; ok && i < users; i += per_read) {
		const uint32_t n = min(per_read, users - i);
		ok = dev.read_bytes(4 + i * USER_RECORD_SIZE, n * USER_RECORD_SIZE, chunk);
		for (uint32_t k = 0; ok && k < n; k++) {
			User u;
			char line[128];
			const size_t len = parse_user(chunk + k * USER_RECORD_SIZE, u) ? format_user_line(u, line, sizeof line) : 0;
			if (!len) continue;
			if (batch.len + len > BODY_MAX && !(ok = post_users(serial))) break;  // the batch is still full
			memcpy(batch.body + batch.len, line, len);
			batch.len += len;
			batch.lines++;
		}
	}
	ok = ok && post_users(serial);
	dev.free_log();
	if (ok) Serial.printf("sync: sent the list of %u user(s)\n", unsigned(users));
	return ok;
}

// The device's serial, kept in flash: a report that the device does not answer needs it, also right
// after a restart.
static char known_serial[33] = "";

static const char* stored_serial() {
	if (!*known_serial) {
		Preferences p;
		if (p.begin("zkpull", true)) {
			p.getString("serial", known_serial, sizeof known_serial);
			p.end();
		}
	}
	return known_serial;
}

static void remember_serial(const char* serial) {
	if (strcmp(stored_serial(), serial) == 0) return;  // written once, not on every run
	strncpy(known_serial, serial, sizeof known_serial - 1);
	Preferences p;
	if (p.begin("zkpull", false)) {
		p.putString("serial", serial);
		p.end();
	}
}

SyncResult run_sync() {
	WiFiClient tcp;
	ZkDevice dev(tcp);
	char serial[33];
	uint32_t records = 0, capacity = 0, buffer_size = 0;
	site_unreachable = false;

	bool ok = dev.connect(settings.device_host.c_str(), settings.device_port, settings.comm_key) && dev.serial_number(serial, sizeof serial) &&
		dev.record_count(records, capacity);
	if (!ok) {
		const char* error = dev.error();
		Serial.printf("sync: device: %s\n", error);
		const bool unreachable = dev.unreachable();
		dev.close();
		if (*stored_serial()) {
			const int status = site_report(known_serial, error);
			if (status != 200) Serial.printf("sync: could not tell the site (%d)\n", status);
		}
		return unreachable ? SyncResult::DeviceUnreachable : SyncResult::Failed;
	}
	remember_serial(serial);

	const int status = site_heartbeat(serial);
	if (status != 200) {
		if (status < 0) site_unreachable = true;
		const char* hint = "site error";
		if (status < 0) hint = "not reachable";
		else if (status == 403) hint = "is the ZK Device enabled?";
		else if (status == 404) hint = "is zk_push installed at the site address?";
		else if (status >= 300 && status < 400) hint = "redirected: set the site address to the final https:// one";
		else if (status == 400) hint = "the site rejected the serial number";
		Serial.printf("sync: device %s: the site answered %d (%s)\n", serial, status, hint);
		dev.close();
		return site_unreachable ? SyncResult::SiteUnreachable : SyncResult::Failed;
	}
	const uint32_t users = dev.user_count();
	if (users != synced_users || ++runs_since_users >= USER_SYNC_RUNS) {
		if (users == 0 || sync_users(dev, serial, users)) {
			synced_users = users;
			runs_since_users = 0;
		} else if (*dev.error()) {
			Serial.printf("sync: users: %s\n", dev.error());  // punches are still sent below
		}
	}
	if (records == 0) {  // nothing to read (a new or cleared log); the device may not prepare an empty buffer
		dev.close();
		return SyncResult::Ok;
	}

	ok = dev.prepare_log(buffer_size);
	if (ok) {
		// The buffer is built after the count was read: a punch in between adds a record.
		const uint32_t in_buffer = (buffer_size - 4) / RECORD_SIZE;
		if (buffer_size < 4 || (buffer_size - 4) % RECORD_SIZE || in_buffer < records || in_buffer - records > 100) {
			Serial.printf("sync: unsupported log format (%u bytes for %u records)\n", unsigned(buffer_size),
				unsigned(records));
			ok = false;
		} else {
			ok = sync_records(dev, serial, in_buffer);
			if (!ok && *dev.error()) Serial.printf("sync: device: %s\n", dev.error());
		}
	}
	dev.free_log();
	dev.close();
	if (ok) return SyncResult::Ok;
	return site_unreachable ? SyncResult::SiteUnreachable : SyncResult::Failed;
}
