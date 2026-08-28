import json, unittest
from types import SimpleNamespace
from pathlib import Path
from agents.tools import run_linter, run_tests, read_file, ToolError, TOOL_DEFINITIONS
from agents.confirm import confirm
from agents.permissions import ReadOnlyRepo

class ToolTests(unittest.TestCase):
    def test_linter_finds_sql_injection(self):
        code="def f(conn,name):\n    sql=f\"SELECT * FROM users WHERE name='{name}'\"\n    return conn.execute(sql)\n"
        r=run_linter(code,'all'); self.assertTrue(any(x['category']=='sql_injection' for x in r['findings']))
    def test_confirmation_rejects_garbage(self): self.assertFalse(confirm('run_linter',{'unexpected':1}).accepted)
    def test_path_traversal_rejected(self):
        with self.assertRaises(ToolError): read_file('../../etc/passwd','utf-8')
    def test_read_handle_has_no_write(self): self.assertFalse(hasattr(ReadOnlyRepo(),'write'))

    def test_tool_schemas_are_strict_and_described(self):
        for tool in TOOL_DEFINITIONS:
            self.assertTrue(tool.get("strict"))
            schema=tool["input_schema"]
            self.assertFalse(schema["additionalProperties"])
            self.assertTrue(schema["required"])
            for prop in schema["properties"].values():
                self.assertTrue(prop.get("description"))
    def test_run_tests_executes_controlled_case(self):
        r=run_tests("def add(a,b):\n    return a+b\n", "assert add(2,3)==5", 1)
        self.assertEqual(r["exit_code"],0)
        self.assertEqual(r["stderr"],"")
    def test_run_tests_confirmation_inspects_stderr_on_zero(self):
        c=confirm("run_tests", {"exit_code":0,"stdout":"","stderr":"Traceback: hidden error"})
        self.assertFalse(c.accepted)
if __name__=='__main__': unittest.main()
