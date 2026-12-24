from moneytrail.guidance import parse_indicators

PAGE = """
<h2>In this guidance</h2><ul><li>General ML/TF indicators</li></ul>
<h2>General ML/TF indicators</h2>
<h3>ML/TF indicators related to client behaviour</h3>
<ul><li>Client is   nervous.</li><li>Client avoids <em>contact</em>.</li></ul>
<h4>Use of nominee</h4><ul><li>Accounts in other names.</li></ul>
<h2>Definitions</h2><ul><li>Not an indicator.</li></ul>
"""


def test_only_indicators_of_the_general_section_are_kept():
    indicators = parse_indicators(PAGE)
    assert [i.text for i in indicators] == [
        "Client is nervous.",
        "Client avoids contact.",
        "Accounts in other names.",
    ]
    assert [i.topic for i in indicators] == ["client behaviour"] * 2 + ["Use of nominee"]
    assert [i.indicator_id for i in indicators] == ["FIN-001", "FIN-002", "FIN-003"]
