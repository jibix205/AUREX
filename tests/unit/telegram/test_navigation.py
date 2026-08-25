from aurex.telegram.navigation import NavigationManager


def test_navigation_back_home_cancel():
 n=NavigationManager();n.open('u','dashboard');n.open('u','risk');assert n.back('u')=='dashboard';assert n.home('u')=='dashboard';assert n.cancel('u')=='dashboard'
