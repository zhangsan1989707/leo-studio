"""内置精简抖音单作品解析核心包。"""

from .core import (  # noqa: F401
    CookieExpiredError,
    DEFAULT_UA,
    DouyinParserError,
    VerifyCheckError,
    cookies_str_to_dict,
    download_binary,
    extract_url_from_text,
    fetch_aweme_detail,
    parse_aweme_detail,
    resolve_aweme_id,
    sanitize_title,
    sign_a_bogus,
    test_cookie_validity,
    validate_cookie_format,
)
