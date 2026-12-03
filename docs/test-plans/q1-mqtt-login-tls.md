# Test plan: Q1, MQTT that a normal Home Assistant can use

Status: written on 2026-12-04, before the code; run the same day, all passed. Results are in section 5.

## 1. Purpose

Queue step Q1 (design.md, "Queue Q1–Q6"). Today the publisher (`python -m modbus_bridge.mqtt`) can only use a broker that allows anonymous, plain connections, so it does not connect to Home Assistant's Mosquitto add-on as it is. Q1 adds:

1. **Login:** `--mqtt-username NAME` and `--mqtt-password-file PATH`. The password is read from a file, like the API token, so it never shows in the process list. A username without a password file, or the other way round, is refused at start.
2. **TLS:** `--mqtt-tls` turns TLS on, checked against the system's trusted CAs; `--mqtt-ca-file PATH` checks against that CA instead (and turns TLS on). The broker's certificate and host name are always checked; there is no "insecure" option. With TLS and no `--mqtt-port`, the port is 8883; otherwise 1883.
3. **HAOS:** with no `--mqtt-host`, the publisher asks the Supervisor for the broker (`GET http://supervisor/services/mqtt` with `SUPERVISOR_TOKEN`) and uses its host, port, username, password and TLS flag. Given options are used as given and the Supervisor is not asked. With no `--mqtt-host` and no Supervisor, it stops with a clear error; it never guesses `localhost` (rule 8). The log says where the broker came from, never the password.
4. **HA restart:** the publisher listens on `homeassistant/status`. When HA sends `online`, every entity config, every state and the device's `online` are sent again.
5. **Origin:** every discovery config carries an `origin` block: name `modbus-bridge`, the installed version, and the repo URL.
6. `INSTALL.md` is updated to match, with a new date.

## 2. Setup

1. The project `.venv`.
2. For the broker steps: `amqtt` 0.12.2 in a scratch environment, on 127.0.0.1 ports 1885 (login required) and 8885 (TLS with login), with a scratch CA and a server certificate for `localhost` made with `openssl`. A second, untrusted CA for the refusal check.
3. The emulator on 127.0.0.1:5122 with `--no-control`, profile `agate-v12r02b60d00-candidate`, and the bridge API on 127.0.0.1:8120. Ports 5120 and 8080 are the owner's run and are left alone.
4. No real Home Assistant or HAOS. The Supervisor is a fake in the unit tests. HA's restart is a `homeassistant/status` = `online` message published by hand.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) the connect call gets username, password, TLS context and port as set, for each mix of options; (2) a username without a password file and the reverse are refused; (3) the Supervisor answer is used only when `--mqtt-host` is missing, and its `ssl` flag turns TLS on; (4) no host and no Supervisor, or a Supervisor error, stops with a clear message; (5) the password is not in any log line; (6) `homeassistant/status` = `online` sends every config, state and `online` again, with the latest values; `offline` sends nothing; (7) the read-back of retained configs still works while the status topic is subscribed; (8) every config has the `origin` block. To check the tests can fail: break the resend so it sends nothing. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .` and `ruff format --check .` | No problems | Any problem |
| T3 | Broker with login (1885): publisher with the right login; then with a wrong password | Right login: the snapshot is published (discovery configs on the broker). Wrong password: refused, logged, retried; no data published | Any not met |
| T4 | Broker with TLS and login (8885): publisher with `--mqtt-ca-file` set to the scratch CA; then with the untrusted CA | Right CA: snapshot published. Untrusted CA: refused with a certificate error; no data published | Any not met |
| T5 | With the publisher running on 1885, publish `homeassistant/status` = `online` by hand | The publisher logs a resend, and the broker sees the configs and states again | Not sent again |
| T6 | `ps` while the publisher runs | No password on the command line | Password visible |
| T7 | Stop everything; check ports 5122, 8120, 1885 and 8885 | All free; owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. A real HAOS Supervisor and a real Mosquitto add-on: the Supervisor answer is faked from its documented shape. It is checked for real in Q4 (the add-on).
2. Client certificates (mutual TLS).
3. A real Home Assistant restart; T5 sends the same message HA sends.
4. MQTT over WebSockets.

## 5. Results

Run on 2026-12-04 on macOS, Python 3.12.15, aiomqtt 2.5.1; broker amqtt 0.12.2 with a password file (Argon2) and a TLS listener using a scratch CA; emulator `agate-v12r02b60d00-candidate` on 5122; API on 8120.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `531 passed` (21 new in `tests/test_mqtt_q1.py`). Checked they can fail: the resend made to send nothing gave 1 failure; put back. |
| T2 | Pass | `All checks passed!`, 95 files already formatted |
| T3 | Pass | Wrong password: `[code:135] Not authorized`, retried every 5 s, 0 configs on the broker. Right login: `Snapshot: 453 points, 1358 messages`; the broker holds 453 configs, 108 enabled by default, each with `origin` = modbus-bridge 0.0.1 and the repo URL. The log names the user, never the password. |
| T4 | Pass | Untrusted CA: `CERTIFICATE_VERIFY_FAILED`, retried, 0 configs. Right CA on `localhost:8885`: snapshot published, 453 configs. Host-name checking is on (T1); a wrong host name was not tried live, as it needs a non-loopback address. |
| T5 | Pass | After `homeassistant/status` = `online`: log "Home Assistant started; sending every entity again"; within 5 s the broker carried 453 configs, 457 states (some are ordinary polls) and the device `online`. |
| T6 | Pass | `ps` shows `--mqtt-password-file …/pw.txt`, not the password. |
| T7 | Pass | Publisher, API, emulator and broker stopped; ports 5122, 8120, 1885 and 8885 free; no traceback in the logs. The owner's run on 5120 and 8080 was not touched. |

**Seen during the run:** on two first reads the amqtt broker delivered each retained config twice to the checking client (906 messages, 453 distinct topics). The publisher sent one snapshot each time (its log), so this is the test broker's delivery, not the publisher.

`INSTALL.md` updated: login and TLS options, the password file, the Mosquitto user, and the dated state.
