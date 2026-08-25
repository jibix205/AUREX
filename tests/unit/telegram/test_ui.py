from aurex.telegram.ui import main_menu


def test_main_menu_uses_inline_callbacks():
 menu=main_menu()
 buttons=[button for row in menu['inline_keyboard'] for button in row]
 assert buttons[0]['callback_data']=='aurex:dashboard'
 assert [button['text'] for button in buttons] == [
  'Dashboard','Trading','Portfolio','Analysis','Reports','Settings','Guide'
 ]
