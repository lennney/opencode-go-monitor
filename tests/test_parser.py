"""Tests for parser module — SolidJS SSR data extraction."""

from __future__ import annotations

import json
import pytest

from src.parser import (
    js_object_to_json,
    extract_records_from_script,
    extract_email,
    extract_quota_from_go_page,
)


# ── js_object_to_json ──────────────────────────────────────────────


class TestJsObjectToJson:
    def test_date_conversion(self):
        """new Date(\"...\") → \"...\" """
        result = js_object_to_json('new Date("2026-01-01T00:00:00Z")')
        assert result == '"2026-01-01T00:00:00Z"'

    def test_date_single_quote(self):
        """new Date('...') → \"...\" """
        result = js_object_to_json("new Date('2026-06-23T00:52:26.000Z')")
        assert result == '"2026-06-23T00:52:26.000Z"'

    def test_bool_conversion(self):
        """!0 → true, !1 → false"""
        assert js_object_to_json("!0") == "true"
        assert js_object_to_json("!1") == "false"

    def test_undefined_conversion(self):
        """undefined → null"""
        assert js_object_to_json("undefined") == "null"
        assert js_object_to_json("x = undefined") == "x = null"

    def test_unquoted_keys_simple(self):
        """{id:\"abc\",model:\"xyz\"} → {\"id\":\"abc\",\"model\":\"xyz\"}"""
        result = js_object_to_json('{id:"abc",model:"xyz"}')
        assert result == '{"id":"abc","model":"xyz"}'

    def test_unquoted_keys_with_spaces(self):
        """{  id  :  \"abc\"  } → \"{\"id\":  \"abc\"  }\" (preserves whitespace, still valid JSON)"""
        result = js_object_to_json('{  id  :  "abc"  }')
        # Should add quotes to 'id' and preserve whitespace (still valid JSON)
        assert '"id"' in result
        assert '"abc"' in result
        assert json.loads(result) == {"id": "abc"}

    def test_unquoted_keys_nested(self):
        """{outer:{inner:1}} → {\"outer\":{\"inner\":1}}"""
        result = js_object_to_json("{outer:{inner:1}}")
        assert result == '{"outer":{"inner":1}}'

    def test_r_prefix_removal(self):
        """$R[27]={key:1} → {\"key\":1}"""
        result = js_object_to_json("$R[27]={key:1}")
        assert result == '{"key":1}'

    def test_r_prefix_nested(self):
        """$R[26]={timeCreated:$R[27]=new Date(\"2026-06-23T00:52:26.000Z\")}"""
        raw = '$R[26]={timeCreated:$R[27]=new Date("2026-06-23T00:52:26.000Z")}'
        result = js_object_to_json(raw)
        assert json.loads(result) == {
            "timeCreated": "2026-06-23T00:52:26.000Z"
        }

    def test_full_record_conversion(self):
        """Full usage record object conversion."""
        raw = (
            '$R[26]={id:"rec_001",'
            'timeCreated:$R[27]=new Date("2026-06-23T00:52:26.000Z"),'
            'model:"deepseek-v4-flash",'
            "inputTokens:169,"
            "outputTokens:855,"
            "reasoningTokens:21,"
            "cost:47272,"
            "cacheReadTokens:74880,"
            "cacheWriteTokens:0,"
            "currency:\"usd\""
            "}"
        )
        result = js_object_to_json(raw)
        obj = json.loads(result)
        assert obj["id"] == "rec_001"
        assert obj["model"] == "deepseek-v4-flash"
        assert obj["inputTokens"] == 169
        assert obj["cost"] == 47272
        assert obj["timeCreated"] == "2026-06-23T00:52:26.000Z"

    def test_string_with_colon_not_confused_as_key(self):
        """Strings containing ':' should not trigger key quoting."""
        raw = '{url:"https://example.com"}'
        result = js_object_to_json(raw)
        assert json.loads(result) == {"url": "https://example.com"}

    def test_string_with_brace_not_confused(self):
        """Strings containing {} should not break the state machine."""
        raw = '{pattern:"a{b}c"}'
        result = js_object_to_json(raw)
        assert json.loads(result) == {"pattern": "a{b}c"}


# ── extract_records_from_script ────────────────────────────────────


class TestExtractRecordsFromScript:
    def test_minimal_script(self):
        """Extract records from a minimal $R array script."""
        script = """
        window.$R = {};
        $R[25] = [
          $R[26]={id:"rec_001",model:"deepseek-v4-flash",inputTokens:169,outputTokens:855,cost:47272},
          $R[28]={id:"rec_002",model:"deepseek-v4-flash",inputTokens:250,outputTokens:1200,cost:52300}
        ];
        """
        records = extract_records_from_script(script)
        assert len(records) == 2
        assert records[0]["id"] == "rec_001"
        assert records[0]["inputTokens"] == 169
        assert records[1]["id"] == "rec_002"
        assert records[1]["inputTokens"] == 250

    def test_handles_nested_braces(self):
        """Records with nested {} are correctly extracted."""
        script = """
        $R[25] = [
          $R[26]={
            id:"rec_001",
            meta:{source:"api",version:2},
            inputTokens:100,
            outputTokens:200
          }
        ];
        """
        records = extract_records_from_script(script)
        assert len(records) == 1
        assert records[0]["id"] == "rec_001"
        assert records[0]["meta"] == {"source": "api", "version": 2}

    def test_filters_non_record_objects(self):
        """Objects without inputTokens should be filtered out."""
        script = """
        $R[25] = [
          $R[26]={name:"config",value:"test"},
          $R[27]={id:"rec_001",inputTokens:100,outputTokens:200}
        ];
        """
        records = extract_records_from_script(script)
        assert len(records) == 1
        assert records[0]["id"] == "rec_001"

    def test_empty_array(self):
        """Empty array should return empty list."""
        script = '$R[25] = [];'
        records = extract_records_from_script(script)
        assert records == []

    def test_no_script_content(self):
        """Empty script returns empty list."""
        assert extract_records_from_script("") == []

    def test_fixture_file(self, sample_usage_html):
        """Test with the fixture HTML file."""
        if not sample_usage_html:
            pytest.skip("fixture file not found")
        records = extract_records_from_script(sample_usage_html)
        assert len(records) >= 2
        # Check first record
        r0 = records[0]
        assert "inputTokens" in r0
        assert "outputTokens" in r0
        assert "cost" in r0
        assert "model" in r0

    def test_with_date_and_r_references(self):
        """Script with new Date() and $R references inside records."""
        script = """
        $R[25] = [
          $R[26]={
            timeCreated:$R[27]=new Date("2026-06-23T00:52:26.000Z"),
            model:"deepseek-v4-flash",
            inputTokens:169,
            outputTokens:855,
            cost:47272
          }
        ];
        """
        records = extract_records_from_script(script)
        assert len(records) == 1
        assert records[0]["timeCreated"] == "2026-06-23T00:52:26.000Z"
        assert records[0]["inputTokens"] == 169


# ── extract_email ──────────────────────────────────────────────────


class TestExtractEmail:
    def test_extract_from_span(self):
        """Extract email from <span class=\"email\">."""
        html = '<div><span class="email">user@example.com</span></div>'
        assert extract_email(html) == "user@example.com"

    def test_extract_from_data_attr(self):
        """Extract email from data-email attribute."""
        html = '<div data-email="test@opencode.ai">User</div>'
        assert extract_email(html) == "test@opencode.ai"

    def test_extract_plain_text(self):
        """Fallback to plain text email regex."""
        html = "<body>Contact: hello@world.com for support</body>"
        assert extract_email(html) == "hello@world.com"

    def test_no_email(self):
        """HTML without email returns empty string."""
        assert extract_email("<html><body>No email here</body></html>") == ""

    def test_empty_html(self):
        """Empty HTML returns empty string."""
        assert extract_email("") == ""


# ── extract_quota_from_go_page ─────────────────────────────────────


class TestExtractQuotaFromGoPage:
    def test_basic_quota(self):
        """Extract quota from /go page SSR."""
        html = (
            '<script>'
            'rollingUsage:$R[15]={status:"ok",resetInSec:3600,usagePercent:45.5}'
            '</script>'
        )
        quota = extract_quota_from_go_page(html)
        assert quota is not None
        assert "rolling" in quota
        assert quota["rolling"]["status"] == "ok"
        assert quota["rolling"]["resetInSec"] == 3600
        assert quota["rolling"]["usagePercent"] == 45.5

    def test_quota_with_surrounding_text(self):
        """Quota embedded in larger script content."""
        html = (
            '<script>'
            'var data = {}; '
            'rollingUsage:$R[15]={status:"ok",resetInSec:7200,usagePercent:12.3}; '
            'var other = 1;'
            '</script>'
        )
        quota = extract_quota_from_go_page(html)
        assert quota is not None
        assert quota["rolling"]["usagePercent"] == 12.3

    def test_no_quota(self):
        """Page without quota returns None."""
        html = "<html><body>No quota here</body></html>"
        assert extract_quota_from_go_page(html) is None

    def test_empty_page(self):
        """Empty page returns None."""
        assert extract_quota_from_go_page("") is None
