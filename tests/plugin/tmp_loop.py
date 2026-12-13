"""TEMPORARY: run the real-helper test N times with page logging."""
import sys, time, unittest
sys.path.insert(0, "tests/plugin")
import support, test_real_helper as t
logs = []
def log(line):
    logs.append("%.3f %s" % (time.monotonic(), line))
orig_log, orig_send = support.FakeHost.helper_log, t.HelperProcess.send
def helper_log(self, line):
    log("err " + line); return orig_log(self, line)
def send(self, message):
    log("send %s" % {k: v for k, v in message.items() if k != "text"}); return orig_send(self, message)
support.FakeHost.helper_log, t.HelperProcess.send = helper_log, send
n = int(sys.argv[1]); passed = 0
for i in range(n):
    logs.clear()
    r = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(t.RealHelperTest).run(r)
    if r.wasSuccessful() and r.testsRun == 1 and not r.skipped:
        passed += 1
    else:
        print("RUN", i, "FAILED", (r.failures + r.errors + r.skipped)[0][1][-600:])
        print("\n".join(logs))
    if i == 0:
        print("\n".join(logs))
    sys.stdout.flush()
print("invisible=%s passed %d of %d" % (t.invisible_mode(), passed, n))
sys.exit(0 if passed == n else 1)
