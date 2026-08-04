class NotificationSubscriber:
 def __init__(self,sender,formatter):self.sender,self.formatter=sender,formatter
 async def handle(self,event):await self.sender.send(self.formatter.format(event))
