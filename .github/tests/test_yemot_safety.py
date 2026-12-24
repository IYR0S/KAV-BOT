import sys, types, unittest, tempfile, os, json, time, hashlib
from unittest.mock import Mock, patch
from pathlib import Path
class Session:
    def __init__(self): self.headers={}
    def get(self,*a,**k): raise AssertionError("NETWORK FORBIDDEN")
    def post(self,*a,**k): raise AssertionError("NETWORK FORBIDDEN")
requests=types.ModuleType("requests"); requests.Session=Session
requests.get=lambda *a,**k: (_ for _ in ()).throw(AssertionError("NETWORK FORBIDDEN"))
sys.modules["requests"]=requests
bs4=types.ModuleType("bs4"); bs4.BeautifulSoup=Mock(); sys.modules["bs4"]=bs4
gtts=types.ModuleType("gtts"); gtts.gTTS=Mock(side_effect=AssertionError("TTS FORBIDDEN")); sys.modules["gtts"]=gtts
import importlib.util
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root))
import sync
spec=importlib.util.spec_from_file_location("nightly",root/".github/scripts/yemot_nightly_rollover.py")
nightly=importlib.util.module_from_spec(spec);spec.loader.exec_module(nightly)
class Response:
    def __init__(self,status=200,data=None,content=b""):
        self.status_code=status; self.data=data or {}; self.content=content
    def json(self): return self.data
    def raise_for_status(self):
        if self.status_code!=200: raise RuntimeError("status")
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def iter_content(self,n): yield self.content
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=os.getcwd(); os.chdir(self.tmp.name)
        sync.RUN.update(deadline=float("inf"), uploads=0,last_write=0,failed=False,halt=False,directory_failures=0,directory_auth_failure=False)
        sync.PHONE_NUMBER="mock";sync.PASSWORD="mock"
        self.payload=b"fake test bytes, not audio";Path("test.bin").write_bytes(self.payload)
    def tearDown(self):
        os.chdir(self.old);self.tmp.cleanup()
    def test_cooldown(self):
        s={}
        sync.halt_yemot(s,"fake timeout")
        self.assertTrue(sync.RUN["halt"])
        self.assertGreater(s[sync.HEALTH_KEY]["cooldown_until"], time.time())
        with patch.object(sync,"should_skip_for_shabbat",return_value=False),patch.object(sync,"load_or_build_acronyms",side_effect=AssertionError("must not fetch")):
            self.assertEqual(sync.main(),2)
    def test_corrupt_state_fails_closed(self):
        Path(sync.STATE_FILE).write_text("{")
        with self.assertRaises(RuntimeError): sync.load_state()
    def pending(self):
        ch={"pending_upload":{"slot":8,"size":len(self.payload),"sha256":hashlib.sha256(self.payload).hexdigest(),"post_id":19,"fingerprint":"mock post"},"last_post_id":18}
        return ch,{"mock":ch}
    def test_acknowledged_after_timeout(self):
        ch,s=self.pending()
        with patch.object(sync,"get_yemot_dir_files",return_value=[(8,"008.wav")]),patch.object(sync.SESSION,"get",return_value=Response(content=self.payload)) as download:
            self.assertTrue(sync.reconcile_pending("2/1/0",ch,s))
        self.assertNotIn("pending_upload",ch);self.assertEqual(ch["last_post_id"],19);self.assertEqual(ch["next_file_num"],9);download.assert_called_once()
    def test_absent_after_timeout(self):
        ch,s=self.pending()
        with patch.object(sync,"get_yemot_dir_files",return_value=[(7,"007.wav")]):
            self.assertTrue(sync.reconcile_pending("2/1/0",ch,s))
        self.assertEqual(ch["last_post_id"],18);self.assertEqual(ch["next_file_num"],8);self.assertNotIn("pending_upload",ch)
    def test_wrong_digest_protects_file(self):
        ch,s=self.pending()
        with patch.object(sync,"get_yemot_dir_files",return_value=[(8,"008.wav")]),patch.object(sync.SESSION,"get",return_value=Response(content=b"wrong")):
            self.assertFalse(sync.reconcile_pending("2/1/0",ch,s))
        self.assertIn("pending_upload",ch);self.assertEqual(ch["last_post_id"],18);self.assertTrue(sync.RUN["halt"])
    def test_response_codes_no_retry(self):
        with patch.object(sync,"pace_yemot_write"),patch.object(sync.SESSION,"post",return_value=Response(200,{"responseStatus":"ERROR","messageCode":110})) as post:
            self.assertFalse(sync.upload_to_yemot("test.bin","2/1/0",8));post.assert_called_once()
        with patch.object(sync,"pace_yemot_write"),patch.object(sync.SESSION,"post",side_effect=TimeoutError("simulated")) as post:
            self.assertFalse(sync.upload_to_yemot("test.bin","2/1/0",8));post.assert_called_once()
        with patch.object(sync,"pace_yemot_write"),patch.object(sync.SESSION,"post",return_value=Response(200,{"responseStatus":"OK"})):
            self.assertTrue(sync.upload_to_yemot("test.bin","2/1/0",8))
    def test_api_key_used_for_directory_and_upload(self):
        with patch.object(sync,"YEMOT_API_KEY","fake-key"),patch.object(sync.SESSION,"get",return_value=Response(200,{"responseStatus":"OK","files":[{"name":"001.wav"}]})) as get:
            self.assertEqual(sync.get_yemot_dir_files("2/1/0"),[(1,"001.wav")])
            self.assertEqual(get.call_args.kwargs["headers"],{"Authorization":"fake-key"})
            self.assertNotIn("token",get.call_args.kwargs["params"])
        with patch.object(sync,"YEMOT_API_KEY","fake-key"),patch.object(sync,"pace_yemot_write"),patch.object(sync.SESSION,"post",return_value=Response(200,{"responseStatus":"OK"})) as post:
            self.assertTrue(sync.upload_to_yemot("test.bin","2/1/0",8))
            self.assertEqual(post.call_args.kwargs["headers"],{"Authorization":"fake-key"})
            self.assertNotIn("token",post.call_args.kwargs["data"])
        with patch.object(sync,"YEMOT_API_KEY",""):
            self.assertEqual(sync.yemot_auth({"path":"x"}),({"path":"x","token":"mock:mock"},{}))
    def test_key_only_main_skips_cooldown_without_legacy(self):
        sync.save_state({sync.HEALTH_KEY:{"cooldown_until": time.time()+60}})
        with patch.object(sync,"YEMOT_API_KEY","fake-key"),patch.object(sync,"PHONE_NUMBER",""),patch.object(sync,"PASSWORD",""),patch.object(sync,"should_skip_for_shabbat",return_value=False),patch.object(sync,"load_or_build_acronyms",side_effect=AssertionError("must not fetch")):
            self.assertEqual(sync.main(),2)
    def test_nightly_api_key_never_logs_in_and_uses_header(self):
        with patch.object(nightly.requests,"get",side_effect=AssertionError("must not log in")):
            client=nightly.YemotClient("","",use_login=True,api_key="fake-key")
        self.assertFalse(client.use_login)
        session=Session()
        with patch.object(client,"sess",return_value=session),patch.object(session,"get",return_value=Response(200,{"responseStatus":"OK"})) as get:
            self.assertEqual(client.get_dir("ivr2:2/1/0")["responseStatus"],"OK")
            self.assertEqual(get.call_args.kwargs["headers"],{"Authorization":"fake-key"})
            self.assertNotIn("token",get.call_args.kwargs["params"])
        with patch.object(client,"sess",return_value=session),patch.object(client,"pace_write"),patch.object(session,"post",return_value=Response(200,{"responseStatus":"OK"})) as post:
            self.assertTrue(client.delete_numeric_wavs(["ivr2:2/1/0/001.wav"])[0])
            self.assertEqual(post.call_args.kwargs["headers"],{"Authorization":"fake-key"})
            self.assertNotIn("token",post.call_args.kwargs["data"])
    def test_single_slow_folder_isolated_then_global_second_failure(self):
        s={}
        sync.defer_directory(s,"2/1/2/1/3","simulated timeout")
        self.assertFalse(sync.RUN["halt"])
        self.assertGreater(s[sync.HEALTH_KEY]["folder_cooldown_until"]["2/1/2/1/3"],time.time())
        sync.RUN["uploads"]=sync.YEMOT_DEGRADED_UPLOAD_LIMIT
        self.assertTrue(sync.budget_exhausted())
        sync.defer_directory(s,"2/1/0","simulated second timeout")
        self.assertTrue(sync.RUN["halt"])
        self.assertGreater(s[sync.HEALTH_KEY]["cooldown_until"],time.time())
    def test_auth_failure_stops_immediately(self):
        with patch.object(sync.SESSION,"get",return_value=Response(403,{"responseStatus":"FORBIDDEN"})):
            self.assertIsNone(sync.get_yemot_dir_files("2/1/0"))
        s={}
        sync.defer_directory(s,"2/1/0","auth failure")
        self.assertTrue(sync.RUN["halt"])
    def test_quarantine_skips_fetch_and_preserves_pending(self):
        ch,s=self.pending()
        with patch.object(sync,"get_yemot_dir_files",return_value=None):
            self.assertFalse(sync.reconcile_pending("2/1/0",ch,s))
        self.assertIn("pending_upload",ch)
        self.assertFalse(sync.RUN["halt"])
        self.assertGreater(s[sync.HEALTH_KEY]["folder_cooldown_until"]["2/1/0"],time.time())
        with patch.object(sync,"should_skip_for_shabbat",return_value=False),patch.object(sync,"load_or_build_acronyms",return_value={}),patch.object(sync,"CHANNEL_ENTRIES",[("a","2/1/0"),("b","2/1/1")]),patch.object(sync,"sync_channel",return_value=False) as run:
            self.assertEqual(sync.main(),2)
        self.assertEqual(run.call_count,1)
        self.assertEqual(run.call_args.args[1],"2/1/1")
    def test_rotating_cursor_stops_after_failure(self):
        sync.save_state({})
        def fail(channel, ext, key, state, db): sync.halt_yemot(state, "simulated")
        with patch.object(sync,"should_skip_for_shabbat",return_value=False),patch.object(sync,"load_or_build_acronyms",return_value={}),patch.object(sync,"CHANNEL_ENTRIES",[("a","2/1/0"),("b","2/1/1")]),patch.object(sync,"sync_channel",side_effect=fail) as run:
            self.assertEqual(sync.main(),2);run.assert_called_once()
        self.assertEqual(sync.load_state()[sync.HEALTH_KEY]["cursor"],1)
    def test_nightly_failed_move_no_further_writes(self):
        client=nightly.YemotClient("mock","mock",use_login=False);session=Session()
        with patch.object(client,"sess",return_value=session),patch.object(client,"pace_write"),patch.object(session,"post",side_effect=TimeoutError()) as post:
            self.assertFalse(client.move_numeric_wav("ivr2:2/1/0/900.wav","ivr2:2/1/0/001.wav")[0])
            self.assertFalse(client.delete_numeric_wavs(["ivr2:2/1/0/899.wav"])[0]);post.assert_called_once()
    def test_nightly_write_budget(self):
        client=nightly.YemotClient("mock","mock",use_login=False)
        client.write_attempts=60
        self.assertFalse(client.can_write())
        self.assertTrue(client.write_failed)
    def test_nightly_delete_failure_stops_before_renumber(self):
        client=Mock()
        client.get_dir.return_value={"files":[{"name":f"{i:03d}.wav"} for i in range(3)]}
        client.delete_numeric_wavs.return_value=(False,{},0)
        result=nightly.rollover_single_extension(client,"2/1/0","a",2,2,1,state_key="a",renumber_threshold=2)
        self.assertFalse(result["ok"]);client.delete_numeric_wavs.assert_called_once();client.move_numeric_wav.assert_not_called()
if __name__=="__main__": unittest.main(verbosity=2)
