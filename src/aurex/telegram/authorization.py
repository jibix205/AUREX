from aurex.telegram.models import AuthorizationPolicy, Role, TelegramUser


class Authorizer:
 def __init__(self,policy:AuthorizationPolicy):self.policy=policy
 def role(self,user:TelegramUser)->Role:
  return Role.ADMIN if user.user_id in self.policy.admins else Role.OPERATOR if user.user_id in self.policy.operators else Role.READ_ONLY if user.user_id in self.policy.read_only else Role.UNKNOWN
 def allowed(self,user:TelegramUser,command:str)->bool:
  role=self.role(user);read={'/status','/health','/accounts','/positions','/orders','/strategies','/risk','/news','/confluence','/metrics','/help','/version','/history'}
  return role in {Role.ADMIN,Role.OPERATOR} or role is Role.READ_ONLY and command in read
