import pytest
from aurex.runtime.models import RuntimeProfile,ServiceRegistration
from aurex.runtime.registry import RuntimeServiceRegistry
def test_registry_duplicate_and_order():
 r=RuntimeServiceRegistry();r.register(ServiceRegistration(service_id='b',service_name='b',startup_order=2));r.register(ServiceRegistration(service_id='a',service_name='a',startup_order=1));assert [x.service_id for x in r.ordered()]==['a','b']
 with pytest.raises(ValueError):r.register(ServiceRegistration(service_id='a',service_name='a'))
