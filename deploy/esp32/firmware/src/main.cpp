// ESP32 pull agent (prototype): every few minutes, send the attendance device's new punches
// to the ERPNext site. Settings come from the setup tool (see settings.h).
#include <Arduino.h>
#include <WiFi.h>
#include <esp_task_wdt.h>

#include "settings.h"
#include "sync.h"

// Reboot if the network has been unusable for this many runs in a row (stuck Wi-Fi stack, ...).
// A device that does not answer on TCP counts too: from here a stuck stack looks the same as a
// device that is off, and a needless reboot costs nothing. Other failures (wrong Comm Key, ZK Device
// not enabled) are not fixed by a reboot, so they don't count.
static constexpr int MAX_NETWORK_FAILURES = 30;
// Restart every few hours whatever happens: a board that runs for days can end up stuck in a state
// none of the checks here see (Wi-Fi or TCP stack), and a restart between runs loses nothing (the
// upload position is saved after each accepted batch, the punches wait on the device).
static constexpr uint32_t RESTART_EVERY_MS = 6UL * 60 * 60 * 1000;
// A run that makes no progress for this long (no data from the device, no answer from the site,
// not back in the loop) is hung: the watchdog restarts the board.
static constexpr uint32_t WATCHDOG_MS = 15UL * 60 * 1000;
static int network_failures = 0;
static bool configured = false;

// The time between runs, telling the watchdog the board is alive (the interval can be up to a day).
static void wait(uint32_t ms) {
	for (const uint32_t start = millis(); millis() - start < ms;) {
		esp_task_wdt_reset();
		delay(1000);
	}
}

static void restart(const char* why) {
	Serial.printf("restarting: %s\n", why);
	delay(1000);
	ESP.restart();
}

static bool ensure_wifi() {
	static bool started = false;
	if (WiFi.status() == WL_CONNECTED) return true;
	if (!started) {
		Serial.printf("wifi: connecting to %s\n", settings.wifi_ssid.c_str());
		// The credentials are in the settings; don't let the Wi-Fi stack keep a second copy in NVS.
		WiFi.persistent(false);
		WiFi.mode(WIFI_STA);
		// No modem sleep: with it, some routers deliver packets to the board late or never (the
		// device's replies time out). The board is mains powered, so the saving does not matter.
		WiFi.setSleep(false);
		WiFi.setAutoReconnect(true);
		WiFi.begin(settings.wifi_ssid.c_str(), settings.wifi_password.c_str());
		started = true;
	} else {
		// After a drop the Wi-Fi stack reconnects by itself; calling begin() while it does fails
		// ("sta is connecting, cannot set config"), so just wait for it.
		Serial.println("wifi: connection lost, waiting for it to reconnect");
	}
	for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) delay(500);
	if (WiFi.status() != WL_CONNECTED) {
		Serial.println("wifi: not connected");
		WiFi.disconnect();  // start the next attempt afresh
		WiFi.begin(settings.wifi_ssid.c_str(), settings.wifi_password.c_str());
		return false;
	}
	Serial.printf("wifi: connected, IP %s\n", WiFi.localIP().toString().c_str());
	return true;
}

void setup() {
	Serial.begin(115200);
	delay(200);
	Serial.println("\nzk pull agent");
	// The core starts the task watchdog with 5 s for the idle task; give it this task, with a timeout
	// longer than any run that is still making progress.
	const esp_task_wdt_config_t watchdog = {.timeout_ms = WATCHDOG_MS, .idle_core_mask = 1, .trigger_panic = true};
	if (esp_task_wdt_reconfigure(&watchdog) != ESP_OK) esp_task_wdt_init(&watchdog);
	esp_task_wdt_add(nullptr);
	configured = load_settings();
	if (configured) {
		Serial.printf("zk pull agent: device %s -> %s every %us\n", settings.device_host.c_str(),
			settings.site_url.c_str(), unsigned(settings.interval_seconds));
	}
}

void loop() {
	esp_task_wdt_reset();
	if (!configured) {  // nothing to do until the setup tool writes settings (it resets the board)
		wait(30000);
		Serial.println("settings: none on this board; write them with the setup tool (deploy/esp32/flasher)");
		return;
	}
	if (millis() >= RESTART_EVERY_MS) restart("every 6 hours");
	bool network_ok = ensure_wifi();
	if (network_ok) {
		const SyncResult result = run_sync();
		network_ok = result != SyncResult::SiteUnreachable && result != SyncResult::DeviceUnreachable;
	}
	network_failures = network_ok ? 0 : network_failures + 1;
	if (network_failures >= MAX_NETWORK_FAILURES) restart("network unusable for too long");
	wait(settings.interval_seconds * 1000UL);
}
