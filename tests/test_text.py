from fundlens.text import name_key


def test_name_key_normalizes_ampersand_punctuation_and_case():
    assert name_key("HDFC Large & Mid-Cap Fund") == "hdfc large and mid cap fund"


def test_name_key_matches_amfi_variants_of_same_scheme():
    assert name_key("Axis Children's Fund") == name_key("AXIS CHILDREN S  FUND")


def test_name_key_handles_curly_quotes_and_extra_spaces():
    assert name_key("  Children’s   Fund ") == "children s fund"
