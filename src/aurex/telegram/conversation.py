"""Secure Telegram conversation controller with expiry, navigation, and text routing."""
from datetime import UTC, datetime, timedelta

from aurex.telegram.session import ConversationState, SessionManager


class ConversationController:
 def __init__(self,sessions:SessionManager,wizard,transport,timeout:timedelta=timedelta(minutes=5),risk_editor=None):
  self.sessions,self.wizard,self.transport,self.timeout,self.risk_editor=sessions,wizard,transport,timeout,risk_editor
 def begin_login(self,user_id):self.wizard.begin(user_id);return self.sessions.transition(user_id,ConversationState.LOGIN_ACCOUNT)
 def begin_risk_edit(self,user_id,field):
  session=self.sessions.transition(user_id,ConversationState.RISK_VALUE);session.values={'risk_field':field};return session
 def cancel(self,user_id):self.sessions.clear(user_id);self.wizard._pending.pop(user_id,None)
 def home(self,user_id):return self.sessions.transition(user_id,ConversationState.IDLE)
 def active(self,user_id):return self.sessions.get(user_id).state is not ConversationState.IDLE
 async def text(self,user_id,chat_id,message_id,text):
  session=self.sessions.get(user_id)
  if datetime.now(UTC)-session.updated_at>self.timeout:self.cancel(user_id);return 'Session expired. Start again.'
  if text.lower()=='/cancel':self.cancel(user_id);return 'Cancelled.'
  if session.state is ConversationState.LOGIN_ACCOUNT:self.wizard.account(user_id,text);self.sessions.transition(user_id,ConversationState.LOGIN_PASSWORD);return 'Enter password.'
  if session.state is ConversationState.LOGIN_PASSWORD:
   try:self.wizard.password(user_id,text)
   finally:await self.transport.delete_message(chat_id,message_id)
   self.sessions.transition(user_id,ConversationState.LOGIN_SERVER);return 'Enter broker server.'
  if session.state is ConversationState.LOGIN_SERVER:
   self.wizard.server(user_id,text)
   try:
    report=await self.wizard.validate_and_store(user_id);self.home(user_id);return f'Login validated for account {report.account.account_number}.'
   except Exception:return 'Login validation failed. Enter broker server again or cancel.'
  if session.state is ConversationState.RISK_VALUE:
   if self.risk_editor is None:return 'Risk editor is unavailable.'
   field=session.values.get('risk_field')
   value=int(text) if field=='max_positions' else text
   session.values.update({'risk_value':value});self.sessions.transition(user_id,ConversationState.RISK_CONFIRM)
   return f'Review risk change: {field} = {value}. Reply CONFIRM to apply or /cancel.'
  if session.state is ConversationState.RISK_CONFIRM:
   if text.strip().lower()!='confirm':return 'Reply CONFIRM to apply this risk change or /cancel.'
   field=session.values.get('risk_field');value=session.values.get('risk_value')
   profile=self.risk_editor.update({field:value});self.home(user_id)
   return f'Risk updated: {field} = {getattr(profile.risk_policy,field)}.'
  return 'Use the menu to begin.'

 def restart_login(self,user_id):return self.begin_login(user_id)
