from aurex.runtime.operator_factory import ProductionOperatorFactory
class X:pass
def test_operator_factory_builds_provider_map_from_public_services():
 f=ProductionOperatorFactory.from_services(X(),X(),lambda:{},lambda:{},lambda:{},X(),X(),X(),X(),X(),X(),X(),X(),X(),X(),X());assert 'runtime' in f.providers and 'strategies' in f.providers
