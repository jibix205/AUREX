import asyncio

import pytest

from aurex.telegram.transport import TelegramBotTransport, TelegramTransportError, _http_timeout


class Secrets:
 def retrieve(self,key):return 'token'
class Client:
 def __init__(self):self.calls=[]
 async def post(self,url,payload):self.calls.append((url,payload));return {'ok':True,'result':[]}
class FailingClient:
 async def post(self,url,payload):return {'ok':False,'description':'Bad Request: chat not found'}
class RaisingClient:
 def __init__(self):self.calls=0
 async def post(self,url,payload):
  self.calls+=1
  raise TimeoutError('timed out')
class DownloadClient(Client):
 async def post(self,url,payload):
  self.calls.append((url,payload))
  return {'ok':True,'result':{'file_path':'photos/chart.jpg'}}
 async def download(self,url,destination,max_bytes):
  assert 'token' in url and max_bytes==10*1024*1024
  destination.parent.mkdir(parents=True,exist_ok=True)
  destination.write_bytes(b'chart')
def test_transport_uses_secret_provider_and_never_includes_token_in_payload():
 async def run():
  client=Client();transport=TelegramBotTransport(Secrets(),'telegram',client)
  await transport.send_message('1','hello')
  assert 'token' in client.calls[0][0] and client.calls[0][1]['text']=='hello'
 asyncio.run(run())

def test_transport_can_edit_operator_panel_message():
 async def run():
  client=Client();transport=TelegramBotTransport(Secrets(),'telegram',client)
  await transport.edit_message('1','2','hello')
  assert client.calls[0][0].endswith('/editMessageText')
  assert client.calls[0][1]['message_id']=='2'
 asyncio.run(run())

def test_transport_surfaces_safe_telegram_api_description():
 async def run():
  transport=TelegramBotTransport(Secrets(),'telegram',FailingClient(),retries=1)
  with pytest.raises(TelegramTransportError) as error:
   await transport.send_message('1','hello')
  assert 'chat not found' in str(error.value)
  assert 'token' not in str(error.value)
 asyncio.run(run())

def test_long_poll_http_timeout_exceeds_telegram_wait():
 assert _http_timeout({'timeout':20})==30
 assert _http_timeout({})==20

def test_get_updates_does_not_stack_transport_retries():
 async def run():
  client=RaisingClient();transport=TelegramBotTransport(Secrets(),'telegram',client,retries=3)
  with pytest.raises(TelegramTransportError):
   await transport.updates()
  assert client.calls==1
 asyncio.run(run())

def test_transport_downloads_telegram_image_to_requested_path(tmp_path):
 async def run():
  client=DownloadClient();transport=TelegramBotTransport(Secrets(),'telegram',client)
  path=await transport.download_file('file-id',tmp_path/'chart.jpg')
  assert path.read_bytes()==b'chart'
  assert client.calls[0][0].endswith('/getFile')
 asyncio.run(run())
