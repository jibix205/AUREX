import os

import pytest

from aurex.secrets import DPAPIUnavailableError, WindowsDPAPISecretProvider


def test_dpapi_requires_windows(tmp_path):
    if os.name == "nt": pytest.skip("DPAPI round-trip requires target-Windows validation.")
    with pytest.raises(DPAPIUnavailableError): WindowsDPAPISecretProvider(tmp_path)
