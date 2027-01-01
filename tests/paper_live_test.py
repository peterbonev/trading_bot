"""The live loop against a stand-in `curl`, so no network is used.

Checks warm-up, the saved calendar, the single-instance lock, a damaged journal
and a clean stop. Usage: python paper_live_test.py <paper_bot> <model>
"""
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time

FAKE = r'''#!/usr/bin/env python3
import math, sys, time, json
url = sys.argv[-1]
if "klines" in url:
    start = int(url.split("startTime=")[1]) // 60000
    now = int(time.time()) // 60
    rows = []
    for m in range(start, min(start + 1000, now)):
        p = lambda k: f"{1.1 + 0.002 * math.sin(k / 700) + 0.0001 * math.sin(k * 1.7):.5f}"
        rows.append([m * 60000, p(m), f"{float(p(m)) + 0.0002:.5f}", f"{float(p(m)) - 0.0002:.5f}", p(m), "1",
                     m * 60000 + 59999, "x"])
    print(json.dumps(rows, separators=(",", ":")))
elif "bookTicker" in url:
    print('{"symbol":"EURUSDT","bidPrice":"1.10000","askPrice":"1.10002"}')
else:
    day = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400))
    print('[{"title":"CPI y/y","country":"USD","date":"%sT08:30:00-05:00","impact":"High"}]' % day)
'''


def main(bot, model):
    with tempfile.TemporaryDirectory() as folder:
        fake = os.path.join(folder, "curl")
        with open(fake, "w") as out:
            out.write(FAKE)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
        env = dict(os.environ, PATH=folder + os.pathsep + os.environ["PATH"])
        data = os.path.join(folder, "data")
        log = os.path.join(folder, "log")
        command = [bot, "--model", model, "--data", data]
        with open(log, "w") as out:
            running = subprocess.Popen(command, env=env, stdout=out, stderr=subprocess.STDOUT)
            try:
                deadline = time.time() + 120
                while "ready:" not in open(log).read():
                    assert running.poll() is None and time.time() < deadline, open(log).read()
                    time.sleep(0.2)
                second = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
                assert second.returncode == 1 and "another bot" in second.stdout, second.stdout
                running.send_signal(signal.SIGTERM)
                assert running.wait(30) == 0
            finally:
                if running.poll() is None:
                    running.kill()
        text = open(log).read()
        assert "PAPER ONLY" in text and "stopped" in text, text
        assert "CPI y/y" in open(os.path.join(data, "calendar_saved.csv")).read()
        with open(os.path.join(data, "journal.jsonl"), "a") as out:
            out.write("not a record\n")
        broken = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
        assert broken.returncode == 1 and "damaged" in broken.stdout, broken.stdout
    print("paper_live_test: ok")


if __name__ == "__main__":
    main(*sys.argv[1:])
