from moneytrail.agent.features import explain


def test_features_are_explained_in_plain_words():
    assert explain("sender_receivers_same_format_72h") == (
        "different accounts paid by the sender, only this type of payment, in 72 hours"
    )
    assert (
        explain("receiver_usd_received_24h") == "US dollars received by the receiver, in 24 hours"
    )
    assert explain("sender_minutes_since_previous") == (
        "minutes since the previous payment of the sender"
    )
    assert "back to this sender" in explain("payments_back_from_receiver_72h")
