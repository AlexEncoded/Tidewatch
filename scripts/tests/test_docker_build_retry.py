import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "docker_build_with_retry.sh"


@unittest.skipIf(os.name == "nt", "the helper test requires a POSIX shell and paths")
class DockerBuildRetryTests(unittest.TestCase):
    def run_with_fake_docker(self, failures_before_success: int) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as temporary_directory:
            temp_path = Path(temporary_directory)
            call_log = temp_path / "docker-calls.txt"
            fake_docker = temp_path / "docker"
            fake_docker.write_text(
                "#!/usr/bin/env bash\n"
                "set -eu\n"
                f"printf '%s\\n' \"$*\" >> {call_log}\n"
                f"if [[ $(wc -l < {call_log}) -le {failures_before_success} ]]; then exit 1; fi\n",
                encoding="utf-8",
            )
            fake_docker.chmod(0o755)
            env = {
                **os.environ,
                "PATH": f"{temp_path}{os.pathsep}{os.environ['PATH']}",
                "DOCKER_BUILD_RETRY_DELAY_SECONDS": "0",
            }
            result = subprocess.run(
                ["bash", str(SCRIPT), "tidewatch-api:test", "apps/api"],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
            calls = call_log.read_text(encoding="utf-8").splitlines()
            return result, calls

    def test_retries_transient_failure_then_succeeds(self) -> None:
        result, calls = self.run_with_fake_docker(failures_before_success=2)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(call == "build --tag tidewatch-api:test apps/api" for call in calls))

    def test_stops_after_three_failed_attempts(self) -> None:
        result, calls = self.run_with_fake_docker(failures_before_success=3)

        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(calls), 3)
        self.assertIn("failed after 3 attempts", result.stderr)


if __name__ == "__main__":
    unittest.main()
