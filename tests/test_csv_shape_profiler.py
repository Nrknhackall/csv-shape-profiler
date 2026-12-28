from __future__ import annotations
import csv,json,subprocess,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from csv_shape_profiler import ProfileError,profile
class CSVProfileTests(unittest.TestCase):
 def setUp(self): self.tmp=tempfile.TemporaryDirectory(prefix="csv profile "); self.path=Path(self.tmp.name)/"input.csv"
 def tearDown(self): self.tmp.cleanup()
 def put(self,data:bytes): self.path.write_bytes(data)
 def test_profile_types_blanks_and_distinct(self):
  self.put(b"id,active,amount,day,note\n1,true,1.5,2026-01-02,hello\n2,false,,2026-01-03,hello\n")
  r=profile(self.path); self.assertEqual((r["rows"],len(r["columns"])),(2,5)); self.assertEqual(r["columns"][0]["types"]["integer"],2); self.assertEqual(r["columns"][1]["types"]["boolean"],2); self.assertEqual(r["columns"][2]["blank"],1); self.assertEqual(r["columns"][3]["types"]["date"],2); self.assertEqual(r["columns"][4]["distinct_count"],1)
 def test_tsv_auto_detection(self):
  self.put(b"name\tvalue\na\t10\nb\t20\n"); r=profile(self.path); self.assertEqual(r["delimiter"],"\t"); self.assertEqual(r["rows"],2)
 def test_quoted_multiline_fields(self):
  self.put(b"id,note\n1,\"line one\nline two\"\n"); r=profile(self.path); self.assertEqual(r["rows"],1); self.assertEqual(r["columns"][1]["types"]["text"],1)
 def test_width_mismatch_and_extra_column(self):
  self.put(b"a,b\n1,2\n3,4,5\n6\n"); r=profile(self.path); self.assertEqual(r["row_width_mismatches"],2); self.assertEqual(r["extra_fields"],1); self.assertEqual(r["missing_fields"],1); self.assertEqual(r["columns"][2]["name"],"extra_1")
 def test_headerless_mode(self):
  self.put(b"1,x\n2,y\n"); r=profile(self.path,has_header=False); self.assertEqual(r["rows"],2); self.assertEqual(r["columns"][0]["name"],"column_1"); self.assertEqual(r["columns"][0]["types"]["integer"],2)
 def test_utf8_bom_and_utf16_auto(self):
  self.put("name,value\né,1\n".encode("utf-8-sig")); self.assertEqual(profile(self.path)["encoding"],"utf-8-sig")
  self.put("name,value\né,1\n".encode("utf-16")); self.assertEqual(profile(self.path)["encoding"],"utf-16")
 def test_utf32_little_and_big_endian_bom_auto(self):
  for data in ("name,value\né,1\n".encode("utf-32"), b"\x00\x00\xfe\xff" + "name,value\né,1\n".encode("utf-32-be")):
   self.put(data); result=profile(self.path)
   self.assertEqual(result["encoding"],"utf-32"); self.assertEqual(result["rows"],1)
   self.assertEqual([column["name"] for column in result["columns"]],["name","value"])
 def test_bad_encoding_rejected(self):
  self.put(b"a,b\n\xff,1\n")
  with self.assertRaises((ProfileError,UnicodeError)): profile(self.path)
 def test_distinct_limit_bounds_memory(self):
  self.put(b"v\na\nb\nc\n"); c=profile(self.path,distinct_limit=2)["columns"][0]; self.assertEqual(c["distinct_count"],2); self.assertFalse(c["distinct_exact"])
 def test_distinct_string_memory_limit_bounds_retained_values(self):
  first="a"*40; second="b"*40; self.put(f"value\n{first}\n{second}\n".encode())
  limit=sys.getsizeof(first); c=profile(self.path,distinct_limit=10,distinct_memory_limit=limit)["columns"][0]
  self.assertEqual(c["distinct_count"],1); self.assertFalse(c["distinct_exact"]); self.assertLessEqual(c["distinct_memory_bytes"],limit)
 def test_malformed_csv_reports_partial_result(self):
  self.put(b"a,b\n1,\"unterminated\n"); r=profile(self.path); self.assertFalse(r["complete"]); self.assertIsNotNone(r["error"])
 def test_values_are_never_in_report(self):
  secret="PRIVATE-CELL-VALUE"; self.put(f"column\n{secret}\n".encode()); out=json.dumps(profile(self.path)); self.assertNotIn(secret,out)
 def test_invalid_file_and_arguments(self):
  with self.assertRaises(ProfileError): profile(self.path)
  self.put(b"a\n1\n")
  with self.assertRaises(ProfileError): profile(self.path,distinct_limit=0)
  with self.assertRaises(ProfileError): profile(self.path,distinct_memory_limit=0)
 def test_cli_json(self):
  self.put(b"a\n1\n"); script=str(Path(__file__).resolve().parents[1]/"csv_shape_profiler.py")
  p=subprocess.run([sys.executable,script,str(self.path),"--format","json"],capture_output=True,text=True,encoding="utf-8")
  self.assertEqual(p.returncode,0,p.stderr); self.assertEqual(json.loads(p.stdout)["rows"],1)
