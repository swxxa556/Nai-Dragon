"""接口行为测试：路径、JSON 形状、校验、事务回滚、导出。

所有请求打到 nailong_test（临时库），每个测试前 conftest 会重灌 seed，
所以这里可以放心改数据。
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from main import create_app


def test_root_lists_routes_without_pages():
    """SERVE_PAGES=false 时，根路径返回接口清单（不是页面）。"""
    with TestClient(create_app()) as client:
        response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert "routes" in body
    assert "GET  /grades" in body["routes"]


def test_grades_shape(client):
    response = client.get("/grades")
    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"updatedAt", "courses", "students", "messages", "notes"}
    assert len(data["students"]) == 5
    assert len(data["courses"]) == 6
    assert len(data["messages"]) == 4
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", data["updatedAt"])

    student = data["students"][0]
    assert set(student) == {"sid", "name", "cls", "status", "last", "scores"}
    assert set(data["courses"][0]) == {"id", "name", "teacher", "credit"}


def test_unscored_scores_are_null_not_zero(client):
    data = client.get("/grades").json()
    values = [score for s in data["students"] for score in s["scores"].values()]
    assert values.count(None) == 11
    assert 0 not in values
    assert sum(1 for value in values if value is not None) == 19


def test_averages_match_frontend(client):
    students = client.get("/api/students").json()
    assert len(students) == 5
    averages = {row["sid"]: row["average"] for row in students}
    assert averages == {
        "2024591827": 85.5,
        "2024591828": 89.7,
        "2024591829": 59.3,
        "2024591830": 79.0,
        "2024591831": 69.5,
    }

    courses = client.get("/api/courses").json()
    assert {row["course_id"]: row["class_average"] for row in courses} == {
        "hug": 73.6,
        "stare": 73.0,
        "phone": 77.0,
        "guitar": 80.5,
        "spa": 79.5,
        "cake": 69.0,
    }


def test_messages_drop_empty_optional_keys(payload_model):
    """空 reply / createdAt 在 to_api_dict 里整个键不出现（不是 null）。"""
    from crud import grades as grades_crud

    messages = grades_crud.to_api_dict(payload_model)["messages"]
    m1 = next(m for m in messages if m["id"] == "m1")
    assert "reply" not in m1  # seed 里 m1 没有回复
    assert m1["createdAt"]  # 这条留言有创建时间
    m4 = next(m for m in messages if m["id"] == "m4")
    assert m4["replied"] is True
    assert "reply" not in m4  # seed 里 m4 没有回复内容


def test_notes_only_non_empty(client):
    assert client.get("/grades").json()["notes"] == {}


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "database": "nailong_test",
        "students": 5,
        "courses": 6,
        "scored": 19,
    }


def test_student_detail(client):
    response = client.get("/api/students/2024591827")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "奶小萌"
    assert body["cls"] == "萌系 2401"
    assert len(body["grades"]) == 6
    assert {g["course_id"] for g in body["grades"]} == {
        "hug",
        "stare",
        "phone",
        "guitar",
        "spa",
        "cake",
    }


def test_student_detail_404(client):
    response = client.get("/api/students/00000000")
    assert response.status_code == 404
    assert response.json() == {"detail": "没有这个学号"}


def test_messages_endpoint(client):
    messages = client.get("/api/messages").json()
    assert len(messages) == 4
    assert messages[0]["id"] == "m1"


def test_put_roundtrip(client, sample_payload):
    before = sample_payload
    response = client.put("/grades", json=before)
    assert response.status_code == 200
    returned = response.json()

    after = client.get("/grades").json()
    # updatedAt 会被刷新成当前时间，其余数据必须一模一样
    assert after["updatedAt"] != before["updatedAt"]
    for key in ("courses", "students", "messages", "notes"):
        assert after[key] == before[key], key
    assert set(returned) == {"updatedAt", "courses", "students", "messages", "notes"}


def test_put_change_score(client, sample_payload):
    payload = sample_payload
    payload["students"][0]["scores"]["hug"] = 99.0
    assert client.put("/grades", json=payload).status_code == 200

    data = client.get("/grades").json()
    changed = next(s for s in data["students"] if s["sid"] == "2024591827")
    assert changed["scores"]["hug"] == 99.0
    assert data["students"][0]["scores"]["stare"] == 88.0  # 其他分不变


def test_put_clear_score_to_null(client, sample_payload):
    payload = sample_payload
    payload["students"][0]["scores"]["hug"] = None
    assert client.put("/grades", json=payload).status_code == 200

    data = client.get("/grades").json()
    student = next(s for s in data["students"] if s["sid"] == "2024591827")
    assert student["scores"]["hug"] is None


def test_put_notes_add_and_remove(client, sample_payload):
    payload = sample_payload
    payload["notes"] = {"2024591827:hug": "抱抱手法很稳"}
    assert client.put("/grades", json=payload).status_code == 200
    assert client.get("/grades").json()["notes"] == {"2024591827:hug": "抱抱手法很稳"}

    payload["notes"] = {}
    assert client.put("/grades", json=payload).status_code == 200
    assert client.get("/grades").json()["notes"] == {}


def test_put_validation(client, sample_payload):
    def bad(mutator):
        import copy

        payload = copy.deepcopy(sample_payload)
        mutator(payload)
        return client.put("/grades", json=payload)

    assert bad(lambda p: p["students"][0]["scores"].__setitem__("hug", 101)).status_code == 422
    assert bad(lambda p: p["students"][0]["scores"].__setitem__("hug", -1)).status_code == 422
    assert bad(lambda p: p["students"][0].__setitem__("sid", "123")).status_code == 422
    assert bad(lambda p: p["students"][0].__setitem__("status", "bad")).status_code == 422
    assert bad(lambda p: p["courses"].append(dict(p["courses"][0]))).status_code == 422
    assert (
        bad(lambda p: p["students"][0]["scores"].__setitem__("不存在", 88)).status_code
        == 422
    )


def test_put_fk_failure_rolls_back(client, sample_payload):
    """留言挂到不存在的学号：数据库外键拒绝，整份数据回滚，不能留半份。"""
    payload = sample_payload
    payload["messages"].append(
        {
            "id": "m999",
            "who": "测试",
            "sid": "99999999",
            "time": "刚刚",
            "text": "这条应该写不进去",
            "replied": False,
        }
    )
    response = client.put("/grades", json=payload)
    assert response.status_code == 400
    assert "error" in response.json()

    data = client.get("/grades").json()
    assert len(data["messages"]) == 4
    assert len(data["students"]) == 5
    assert len(data["courses"]) == 6


def test_put_empty_clears_business_tables(client):
    response = client.put(
        "/grades",
        json={"courses": [], "students": [], "messages": [], "notes": {}},
    )
    assert response.status_code == 200
    data = client.get("/grades").json()
    assert data["courses"] == []
    assert data["students"] == []
    assert data["messages"] == []
    assert data["notes"] == {}


def test_put_is_idempotent(client):
    minimal = {
        "courses": [{"id": "hug", "name": "抱抱工程学", "teacher": "奶萌导师", "credit": 3}],
        "students": [
            {
                "sid": "2024591827",
                "name": "奶小萌",
                "cls": "萌系 2401",
                "status": "ok",
                "last": "今天 09:12",
                "scores": {"hug": 88.0},
            }
        ],
        "messages": [],
        "notes": {"2024591827:hug": "表现很好"},
    }
    assert client.put("/grades", json=minimal).status_code == 200
    first = client.get("/grades").json()
    assert client.put("/grades", json=first).status_code == 200
    second = client.get("/grades").json()
    for key in ("courses", "students", "messages", "notes"):
        assert first[key] == second[key]


def test_put_ignores_unknown_fields(client, sample_payload):
    payload = sample_payload
    payload["unexpected"] = {"anything": 1}
    payload["students"][0]["extra"] = "ignored"
    assert client.put("/grades", json=payload).status_code == 200


def test_export_csv(client):
    response = client.get("/api/export/report")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")

    lines = response.text.lstrip("\ufeff").splitlines()
    assert len(lines) == 31  # 表头 + 30 行
    assert lines[0] == "sid,student,cls,course,teacher,credit,score,rating"
    assert sum(1 for line in lines[1:] if ",," in line) == 11
