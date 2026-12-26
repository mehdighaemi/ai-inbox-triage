import statistics, threading, time, unittest
from concurrent.futures import ThreadPoolExecutor

from tests.helpers import Env

RESULT = {}


class TestLoad(unittest.TestCase):
    def test_light_load_240_messages_20_clients(self):
        env = Env()
        try:
            latencies, errors, statuses = [], [], []
            lock = threading.Lock()

            def one(i):
                start = time.perf_counter()
                try:
                    status, body = env.post_inbox({
                        "message": "Hi, pricing for team %d and a demo please?" % i,
                        "sender": "user%d@example.com" % i, "channel": "email",
                        "message_id": "load-%d" % i})
                    with lock:
                        statuses.append(body.get("final_status"))
                        if status != 202:
                            errors.append(status)
                except Exception as e:
                    with lock:
                        errors.append(str(e))
                finally:
                    with lock:
                        latencies.append((time.perf_counter() - start) * 1000)

            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=20) as pool:
                list(pool.map(one, range(240)))
            elapsed = time.perf_counter() - start
            latencies.sort()
            def pct(p):
                return latencies[min(len(latencies) - 1, int(len(latencies) * p))]
            RESULT.update({
                "requests": 240, "clients": 20, "errors": len(errors),
                "awaiting_approval": statuses.count("awaiting_approval"),
                "req_per_s": round(240 / elapsed, 1),
                "p50_ms": round(statistics.median(latencies), 1),
                "p95_ms": round(pct(0.95), 1), "p99_ms": round(pct(0.99), 1),
            })
            print("LOAD", RESULT)
            self.assertEqual(len(errors), 0)
            self.assertEqual(statuses.count("awaiting_approval"), 240)
            self.assertEqual(len(env.mock.state.claude_requests), 240)
            self.assertEqual(len(env.mock.state.telegram_messages), 240)
        finally:
            env.stop()


if __name__ == "__main__":
    unittest.main()
