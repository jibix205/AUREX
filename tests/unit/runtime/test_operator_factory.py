from aurex.runtime.operator_factory import ProductionOperatorFactory


class T:pass
class C:pass
def test_production_operator_factory_is_dependency_injected():
 f=ProductionOperatorFactory(T(),C(),{},None,None,None,None,None,None,None,None,None);assert f.services['strategies'] is None
