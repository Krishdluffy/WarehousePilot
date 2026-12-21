"""Run the local monitoring pair with Windows releases unpacked outside Git."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

config = Path(__file__).resolve().parent
root = Path(os.getenv("WP_MONITOR_HOME", config.parents[2] / "work" / "wp-monitor")).resolve()
prom = root / "prometheus-3.17.0.windows-amd64"
grafana = root / "grafana-13.4.0"
runtime = root / "runtime"
stop = runtime / "stop"


def render():
    for key in ("cloud", "metrics", "grafana"):
        if len((config / (key+".key")).read_text().strip()) < 32:
            raise SystemExit("Use separate keys of at least 32 characters.")
    for sub in ("data", "plugins", "logs", "provisioning/dashboards", "provisioning/datasources", "dashboards"):
        (runtime / sub).mkdir(parents=True, exist_ok=True)
    def write(dest, text):
        (runtime / dest).write_text(text, encoding="utf-8")

    write("prometheus.yml", (config / "prometheus.yml").read_text()
          .replace("host.docker.internal", "127.0.0.1")
          .replace("/run/secrets/local", (config / "metrics.key").as_posix())
          .replace("/run/secrets/cloud", (config / "cloud.key").as_posix())
          .replace("/etc/prometheus/rules.yml", (config / "rules.yml").as_posix()))
    write("provisioning/datasources/prometheus.yml", (config / "datasource.yml").read_text()
          .replace("http://prometheus:", "http://127.0.0.1:"))
    write("provisioning/dashboards/warehouse.yml", (config / "provider.yml").read_text()
          .replace("/var/lib/warehousepilot", (runtime / "dashboards").as_posix()))
    write("dashboards/dashboard.json", (config / "dashboard.json").read_text())
    write("grafana.ini", f"""[paths]
data = {(runtime / 'data').as_posix()}
logs = {(runtime / 'logs').as_posix()}
plugins = {(runtime / 'plugins').as_posix()}
provisioning = {(runtime / 'provisioning').as_posix()}
[server]
http_addr = 127.0.0.1
http_port = 3000
[security]
admin_password = $__file{{{(config / 'grafana.key').as_posix()}}}
[auth.anonymous]
enabled = true
org_role = Viewer
[dashboards]
default_home_dashboard_path = {(runtime / 'dashboards/dashboard.json').as_posix()}
[analytics]
reporting_enabled = false
check_for_updates = false
check_for_plugin_updates = false
[plugins]
preinstall_disabled = true
""")
    subprocess.run([prom / "promtool.exe", "check", "config", runtime / "prometheus.yml"], check=True)


def main():
    if sys.argv[1:] == ["stop"]:
        stop.touch()
        return
    for port in [3000, 9090]:
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"Port {port} is already in use.")
    render()
    stop.unlink(missing_ok=True)
    processes = []
    try:
        for name, command in [
            ("prometheus", [prom / "prometheus.exe", "--config.file=prometheus.yml",
                "--storage.tsdb.path=samples", "--storage.tsdb.retention.time=7d",
                "--storage.tsdb.retention.size=512MB", "--web.listen-address=127.0.0.1:9090"]),
            ("grafana", [grafana / "bin/grafana.exe", "server", "--homepath", grafana,
                         "--config", runtime / "grafana.ini"])
        ]:
            with (runtime / (name+".log")).open("w") as log:
                processes.append(subprocess.Popen(command, cwd=runtime, stdout=log, stderr=log,
                                                  creationflags=subprocess.CREATE_NO_WINDOW))
        while not stop.exists():
            if any(p.poll() is not None for p in processes):
                raise SystemExit(f"Monitoring process exited. Check logs in {runtime}")
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


if __name__ == "__main__":
    main()
