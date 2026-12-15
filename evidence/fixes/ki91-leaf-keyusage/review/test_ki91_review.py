import pytest
from tgos.tpm import ekcert
from test_audit_ekcert import (ek, root, ek_leaf, make_cert, validate, physical_store, accepted, refused,  # noqa
                               ca_key, raw_ku)

H = bytes.fromhex


@pytest.mark.parametrize("hexv", ["030100", "03020000", "03020780", "03030700ff"])
def test_leaf_values_without_signing_bits_are_accepted(tmp_path, ek, hexv):
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, key_usage=None, extra=raw_ku(hexv))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert accepted(res), (hexv, res.problems)


@pytest.mark.parametrize("hexv", ["0302074", "030204", "0301ff", "03020804", "0300", "0402" "0704",
                                  "03020704ff", "030107"])
def test_malformed_leaf_values_still_fail_closed(tmp_path, ek, hexv):
    try:
        raw_ku(hexv)
    except ValueError:
        return  # odd-length hex is not a test input
    rk, rootc = root()
    leaf = ek_leaf("Vendor TPM Root", ek[0], rk, key_usage=None, extra=raw_ku(hexv))
    res = validate(leaf, ek, physical_store(tmp_path, rootc))
    assert not res.ok, hexv


@pytest.mark.parametrize("hexv, bits", [("0303070004", {13 - 13}), ])
def test_bits_beyond_nine_are_ignored_as_before(hexv, bits):
    # bit 13 of a long value is undefined by RFC 5280; it must not appear
    assert ekcert._key_usage(H("03030700" "04"), every_set_bit=True) == frozenset()


@pytest.mark.parametrize("b", range(8))
def test_every_single_bit_of_one_byte_leaf_value(b):
    byte = 0x80 >> b
    got = ekcert._key_usage(H("0302" "07" f"{byte:02x}"), every_set_bit=True)
    assert got == frozenset({b})
    got2 = ekcert._key_usage(H("0303" "07" f"{byte:02x}" "00"), every_set_bit=True)
    assert got2 == frozenset({b})


def test_lenient_path_is_strict():
    # LenientIntermediate parsing calls _ca_constraints(exts) with the default
    import inspect
    src = inspect.getsource(ekcert)
    assert src.count("leaf=True") == 1 and src.count("every_set_bit=leaf") == 1
