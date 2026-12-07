import hashlib,json,zipfile
import pytest
from backend.app.storage import Store
from backend.app.checkpoints import signature,read_checkpoint
from tools.share_saved_data import build,install

def test_replay_and_native_import(tmp_path):
 s=Store(tmp_path/'source');rid='a'*32;s.update({'id':rid,'status':'stopped','tick':0,'checkpoint_tick':0});d=s.path(rid)
 s.write_json(d/'frames/000000.json',{'tick':0})
 (d/'provider-transcripts.jsonl').write_text(json.dumps({'encrypted_content':'opaque'})+'\n',encoding='utf-8')
 cp=d/'checkpoints/000000';cp.mkdir(parents=True);files={}
 for name in ['engine.bin','service.bin']:
  (cp/name).write_bytes(b'never unpickled');files[name]=hashlib.sha256((cp/name).read_bytes()).hexdigest()
 m={'version':1,'run_id':rid,'tick':0,'files':files};m['signature']=signature(s,m);s.write_json(cp/'manifest.json',m)
 archive=tmp_path/'data.zip';published=build(s.root,archive)
 with zipfile.ZipFile(archive) as z:
  assert not any('checkpoint-key' in n or 'index.sqlite' in n for n in z.namelist())
  assert b'encrypted_content' not in z.read('runs/'+rid+'/provider-transcripts.jsonl')
 dest=tmp_path/'replay';install(archive,dest,published['archive_sha256'])
 assert 'checkpoint_tick' not in Store(dest).get(rid)
 assert Store(dest).frame(rid)['tick']==0
 with pytest.raises(ValueError,match='empty'):install(archive,dest,published['archive_sha256'])
 with pytest.raises(ValueError,match='SHA-256'):install(archive,tmp_path/'bad','0'*64)
 native=tmp_path/'native';install(archive,native,published['archive_sha256'],True)
 local=Store(native);read_checkpoint(local,local.path(rid),0)
 assert (s.root/'.checkpoint-key').read_bytes()!=(native/'.checkpoint-key').read_bytes()
 s.write_json(d/'config.json',{'key':'sk-proj-'+('x'*40)})
 with pytest.raises(ValueError,match='Credential-like'):build(s.root,tmp_path/'bad.zip')
