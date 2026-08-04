"""Operator page navigation state; no trading/business state is stored."""
class NavigationManager:
 def __init__(self):self._stacks={}
 def open(self,user,page):self._stacks.setdefault(user,[]).append(page);return page
 def back(self,user):
  stack=self._stacks.get(user,[])
  if len(stack)>1:stack.pop()
  return stack[-1] if stack else 'dashboard'
 def home(self,user):self._stacks[user]=['dashboard'];return 'dashboard'
 def cancel(self,user):self._stacks.pop(user,None);return 'dashboard'
