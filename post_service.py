"""Flask와 MCP에서 공유하는 게시글 조회 및 JSON 변환."""
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId

SEOUL_TZ = ZoneInfo("Asia/Seoul")
POST_NOT_FOUND = "해당 게시글이 없습니다."


def utc_timestamp(value):
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def post_summary(post):
    return {
        "id": str(post["_id"]),
        "title": post["title"],
        "author": post.get("author") or "익명",
        "tags": post.get("tags") or [],
        "created_at": utc_timestamp(post.get("created_at")),
    }


def find_post(posts, post_id):
    if not ObjectId.is_valid(post_id):
        return None
    return posts.find_one({"_id": ObjectId(post_id)})


def post_detail_data(post):
    comments = [
        {
            "author": comment.get("author") or "익명",
            "body": comment.get("body", ""),
            "created_at": utc_timestamp(comment.get("created_at") or comment.get("createdAt")),
        }
        for comment in post.get("comments") or []
    ]
    return {**post_summary(post), "body": post.get("body", ""), "comments": comments}


def seoul_midnight(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("날짜를 YYYY-MM-DD 형식으로 입력하세요.")
    try:
        return datetime.combine(date.fromisoformat(value), time.min, SEOUL_TZ)
    except ValueError:
        raise ValueError("존재하지 않는 날짜입니다.") from None


def search_filter(keyword, tag, author, start_date, end_date):
    query = {}
    if keyword:
        pattern = re.compile(re.escape(keyword), re.IGNORECASE)
        query["$or"] = [{key: pattern} for key in ("title", "body", "comments.body")]
    if tag:
        query["tags"] = tag
    if author:
        query["author"] = author

    period = {}
    if start_date:
        period["$gte"] = seoul_midnight(start_date)
    if end_date:
        # 종료일 자정부터 다음 날 자정 직전까지 모두 포함한다.
        try:
            period["$lt"] = seoul_midnight(end_date) + timedelta(days=1)
        except OverflowError:
            raise ValueError("종료일이 지원하는 날짜 범위를 초과합니다.") from None
    if start_date and end_date and period["$gte"] >= period["$lt"]:
        raise ValueError("시작일이 종료일보다 늦습니다.")
    if period:
        query["created_at"] = period
    if not query:
        raise ValueError("검색 조건을 하나 이상 입력하세요.")
    return query
