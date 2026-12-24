import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from load_raw import parse_patterns

ROW = "2022/09/01 00:06,021174,800737690,012,80011F990,2848.96,Euro,2848.96,Euro,ACH,1"


def test_each_block_becomes_its_own_scheme():
    text = f"""BEGIN LAUNDERING ATTEMPT - FAN-OUT:  Max 16-degree Fan-Out
{ROW}
{ROW}
END LAUNDERING ATTEMPT - FAN-OUT

BEGIN LAUNDERING ATTEMPT - STACK
{ROW}
END LAUNDERING ATTEMPT - STACK
"""
    result = parse_patterns(text)
    assert result["scheme_number"].tolist() == ["1", "1", "2"]
    assert result["scheme_type"].tolist() == ["FAN-OUT", "FAN-OUT", "STACK"]
    assert result["from_bank"].tolist() == ["021174"] * 3  # leading zeros are kept


def test_a_transaction_outside_a_block_is_an_error():
    with pytest.raises(ValueError):
        parse_patterns(ROW)
