"""Atomic non-secret runtime-profile persistence."""
import json
import shutil
from datetime import UTC,datetime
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
  audit=self.path.parent/'runtime_profile…29518 tokens truncated…dence/100),timestamp=datetime.now(UTC),timeframe='M5',entry_price=float(price),stop_loss=float(stop),take_profit=float(target),metadata={'risk_reward':str(self.configuration.reward_risk),'confidence_score':str(confidence),'atr':str(atr),'rsi':str(rsi),'spread':str(tick.spread),'ema20':str(e20),'ema50':str(e50),'ema200':str(e200),'session':'New York','new_york_open':str(session.new_york_open),'trend':trend})
