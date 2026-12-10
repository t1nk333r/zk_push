#include "site.h"

#include <HTTPClient.h>
#include <WiFiClient.h>
#include <WiFiClientSecure.h>
#include <esp_task_wdt.h>

#include "settings.h"

static constexpr uint32_t HTTP_TIMEOUT_MS = 30000;
static constexpr unsigned long TLS_HANDSHAKE_TIMEOUT_S = 30;  // the client default is 120 s

// Runs one request with a fresh client; https checks the site against settings.root_ca.
template <typename Fn>
static int with_http(const String& url, Fn request) {
	const bool https = url.startsWith("https://");
	if (https && settings.root_ca.isEmpty()) {
		Serial.println("site: https needs the site's root certificate in the settings");
		return -1;
	}
	WiFiClient plain;
	WiFiClientSecure secure;
	if (https) {
		secure.setCACert(settings.root_ca.c_str());  // may hold several PEM certificates, one after another
		secure.setHandshakeTimeout(TLS_HANDSHAKE_TIMEOUT_S);
	}
	HTTPClient http;
	http.setTimeout(HTTP_TIMEOUT_MS);
	if (!http.begin(https ? static_cast<WiFiClient&>(secure) : plain, url)) return -1;
	const int status = request(http);
	http.end();
	esp_task_wdt_reset();  // the site answered (or timed out): the run is moving
	return status;
}

static String iclock_url(const char* endpoint, const String& query) {
	String base(settings.site_url);
	while (base.endsWith("/")) base.remove(base.length() - 1);
	return base + "/iclock/" + endpoint + "?" + query;
}

static String cdata_url(const char* serial, const char* query) {
	return iclock_url("cdata", String("SN=") + serial + "&" + query);  // serials are letters and digits only
}

static String url_encode(const char* s) {
	static const char hex[] = "0123456789ABCDEF";
	String out;
	for (; *s; s++) {
		const unsigned char c = *s;
		if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~') {
			out += char(c);
		} else {
			out += '%';
			out += hex[c >> 4];
			out += hex[c & 15];
		}
	}
	return out;
}

int site_heartbeat(const char* serial) {
	return with_http(cdata_url(serial, "options=all"), [](HTTPClient& http) { return http.GET(); });
}

int site_report(const char* serial, const char* error) {
	// The serial in ID, not SN: a site without this endpoint refuses the request instead of counting it
	// as a sign of life from the device.
	const String url = iclock_url("agentstatus", String("ID=") + serial + "&error=" + url_encode(error));
	return with_http(url, [](HTTPClient& http) { return http.GET(); });
}

int site_post(const char* serial, const char* table, const char* body, size_t len) {
	return with_http(cdata_url(serial, (String("table=") + table).c_str()), [&](HTTPClient& http) {
		http.addHeader("Content-Type", "text/plain");
		const int status = http.POST((uint8_t*)body, len);
		// Only the site's "OK: <n>" means stored: a proxy, captive portal or wrong path can also answer
		// 200, and progress saved after that would skip these punches for good.
		if (status == 200 && !http.getString().startsWith("OK")) {
			Serial.println("site: HTTP 200 but not the site's OK (wrong site address, proxy or captive portal?)");
			return 0;
		}
		return status;
	});
}
