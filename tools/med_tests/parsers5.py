assert parse_duration("1h30m15s") == 5415
assert parse_duration("45s") == 45 and parse_duration("2h") == 7200 and parse_duration("3m") == 180
assert compare_semver("1.2.10", "1.2.9") == 1
assert compare_semver("2.0.0", "2.0.0") == 0 and compare_semver("0.9.9", "1.0.0") == -1
assert parse_csv_line('a,"b,c",d') == ["a", "b,c", "d"]
assert parse_csv_line('"say ""hi""",,x') == ['say "hi"', "", "x"]
assert parse_query("a=1&b=two&a=3") == {"a": ["1", "3"], "b": ["two"]}
assert parse_query("q=hello+world&x=%41%42") == {"q": ["hello world"], "x": ["AB"]}
assert parse_size("1.5KB") == 1536 and parse_size("2MB") == 2097152
assert parse_size("10B") == 10 and parse_size("1GB") == 1073741824
