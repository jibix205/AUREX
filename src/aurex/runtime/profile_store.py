"""Atomic non-secret runtime-profile persistence."""
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from aurex.runtime.profile import RuntimeProfileConfiguration, load_runtime_profile


class RuntimeProfileStore:
 def __init__(self,path:Path):self.path=path
 def save(self,profile:RuntimeProfileConfiguration):
  self.path.parent.mkdir(parents=True,exist_ok=True)
  if self.path.exists():self._archive('save')
  tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(profile.model_dump(mode='json'),indent=2),encoding='utf-8');tmp.replace(self.path)
  self._audit('save',profile.profile_name)
 def load(self):return load_runtime_profile(self.path)
 def history(self):
  directory=self._history_dir()
  if not directory.exists():return ()
  return tuple(sorted((x.stem,x.stat().st_mtime) for x in directory.glob('*.json')))
 def rollback(self,version_id:str):
  source=self._history_dir()/f'{Path(version_id).stem}.json'
  if not source.exists():raise FileNotFoundError(version_id)
  self._archive('rollback')
  shutil.copyfile(source,self.path)
  profile=self.load();self._audit('rollback',version_id);return profile
 def audit_history(self):
  audit=self.path.parent/'runtime_profile_audit.jsonl'
  if not audit.exists():return ()
  return tuple(json.loads(line) for line in audit.read_text(encoding='utf-8').splitlines() if line)
 def _history_dir(self):return self.path.parent/'history'
 def _archive(self,reason):
  history=self._history_dir();history.mkdir(parents=True,exist_ok=True)
  stamp=datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')
  shutil.copyfile(self.path,history/f'{stamp}-{reason}.json')
 def _audit(self,action,detail):
  audit=self.path.parent/'runtime_profile_audit.jsonl'
  payload={'timestamp':datetime.now(UTC).isoformat(),'action':action,'detail':detail}
  with audit.open('a',encoding='utf-8') as file:file.write(json.dumps(payload,sort_keys=True)+'\n')
