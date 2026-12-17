assert slugify("Hello, World!") == "hello-world"
assert slugify("  --Multi   Space__Here-- ") == "multi-space-here"
assert flatten([1, [2, [3, [4]], 5], [], [[6]]]) == [1, 2, 3, 4, 5, 6]
assert roman_to_int("MCMXCIV") == 1994 and roman_to_int("IX") == 9
assert int_to_roman(3999) == "MMMCMXCIX" and int_to_roman(44) == "XLIV"
wf = word_freq("The cat and THE hat; the end.")
assert wf["the"] == 3 and wf["cat"] == 1 and "" not in wf
assert is_valid_ipv4("192.168.0.1") and not is_valid_ipv4("256.1.1.1")
assert not is_valid_ipv4("1.2.3") and not is_valid_ipv4("01.2.3.4") and not is_valid_ipv4("a.b.c.d")
assert merge_intervals([[5, 7], [1, 3], [2, 4], [8, 8]]) == [[1, 4], [5, 7], [8, 8]]
assert merge_intervals([]) == []
assert caesar("Hello, World!", 3) == "Khoor, Zruog!" and caesar("abc", -1) == "zab"
