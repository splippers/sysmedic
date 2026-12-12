"""The rescue menu must fit short and narrow screens (keys and prompt stay visible)."""
import os, re, subprocess, sys, unittest
LIB = os.path.join(os.path.dirname(__file__), "..", "staging", "shared", "usr", "local", "lib", "sysmedic")
CODE = "import os;os.environ['COLUMNS']='%d';os.environ['LINES']='%d';import menuview;menuview.main()"
ANSI = re.compile(r"\x1b\[[0-9;]*m")

class FitTests(unittest.TestCase):
    def render(self, cols, rows):
        env = dict(os.environ, NO_COLOR="1", COLUMNS=str(cols), LINES=str(rows))
        out = subprocess.run([sys.executable, "-c", CODE % (cols, rows)], cwd=LIB, env=env, capture_output=True, text=True).stdout
        return [ANSI.sub("", l) for l in out.splitlines()]

    def test_fits_common_consoles(self):
        for cols, rows in [(80, 24), (80, 25), (100, 30), (120, 40), (80, 18), (60, 20), (40, 15)]:
            lines = self.render(cols, rows)
            self.assertLessEqual(len(lines), max(8, rows - 3), (cols, rows, len(lines)))
            self.assertLessEqual(max(len(l) for l in lines), cols, (cols, rows))

    def test_every_key_still_listed_on_a_small_screen(self):
        text = "\n".join(self.render(80, 24))
        for key in ["S", "T", "1", "2", "9", "17", "0", "D", "V"]:
            self.assertRegex(text, r"(^|\s)%s(\s|$)" % key)

if __name__ == "__main__":
    unittest.main()
