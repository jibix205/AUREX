from aurex.security import SecretProviderAdapter, SecretReference


class P:
 def retrieve(self,n):return 'value' if n=='x' else None
def test_adapter_and_reference_do_not_contain_secret_value():
 p=SecretProviderAdapter(P());assert p.get_secret('x')=='value' and p.has_secret('x') and not p.has_secret('y');assert 'value' not in repr(SecretReference(name='x'))
