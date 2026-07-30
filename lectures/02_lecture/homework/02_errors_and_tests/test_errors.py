"""Тесты к ДЗ 2: Error handling и тестирование."""

import inspect
import os
import sys
from concurrent.futures import ThreadPoolExecutor
import pytest
from starlette.testclient import TestClient

sys.path.insert(0, os.path.dirname(__file__))

import task

client = TestClient(task.app)


@pytest.fixture(autouse=True)
def reset_application_state():
    """Очищает глобальные данные перед каждым тестом."""

    task.ITEMS.clear()
    task.NEXT_ID = 1
    task.COUNTER = 0

    yield

    task.ITEMS.clear()
    task.NEXT_ID = 1
    task.COUNTER = 0


class TestListItems:
    def test_empty_list(self):
        resp = client.get("/items")

        assert resp.status_code == 200
        assert resp.json() == {"items": []}

    def test_list_contains_created_items(self):
        first_id = client.post(
            "/items",
            json={"name": "Первый"},
        ).json()["id"]

        second_id = client.post(
            "/items",
            json={"name": "Второй"},
        ).json()["id"]

        resp = client.get("/items")

        assert resp.status_code == 200
        assert resp.json() == {
            "items": [
                {"id": first_id, "name": "Первый"},
                {"id": second_id, "name": "Второй"},
            ]
        }


class TestCreateItem:
    def test_create_returns_201(self):
        resp = client.post(
            "/items",
            json={"name": "Новый"},
        )

        assert resp.status_code == 201

    def test_create_returns_id(self):
        resp = client.post(
            "/items",
            json={"name": "Тест"},
        )

        data = resp.json()

        assert "id" in data
        assert isinstance(data["id"], int)

    def test_create_extra_field_ignored(self):
        resp = client.post(
            "/items",
            json={
                "name": "OK",
                "extra": "ignored",
            },
        )

        assert resp.status_code == 201

    def test_create_missing_name(self):
        resp = client.post(
            "/items",
            json={},
        )

        assert resp.status_code == 422

    def test_ids_increase(self):
        first_id = client.post(
            "/items",
            json={"name": "Первый"},
        ).json()["id"]

        second_id = client.post(
            "/items",
            json={"name": "Второй"},
        ).json()["id"]

        assert second_id == first_id + 1


class TestGetItem:
    def test_get_existing(self):
        created = client.post(
            "/items",
            json={"name": "Для поиска"},
        ).json()

        item_id = created["id"]

        resp = client.get(f"/items/{item_id}")

        assert resp.status_code == 200
        assert resp.json() == {
            "id": item_id,
            "name": "Для поиска",
        }

    def test_get_not_found(self):
        resp = client.get("/items/999999")

        assert resp.status_code == 404
        assert resp.json() == {
            "detail": "Item not found",
        }

    def test_content_type(self):
        resp = client.get("/items/999999")

        assert "application/json" in resp.headers["content-type"]


class TestUpdateItem:
    def test_update_existing(self):
        created = client.post(
            "/items",
            json={"name": "Старое"},
        ).json()

        item_id = created["id"]

        resp = client.put(
            f"/items/{item_id}",
            json={"name": "Новое"},
        )

        assert resp.status_code == 200
        assert resp.json() == {
            "id": item_id,
            "name": "Новое",
        }

    def test_update_not_found(self):
        resp = client.put(
            "/items/999999",
            json={"name": "X"},
        )

        assert resp.status_code == 404
        assert resp.json() == {
            "detail": "Item not found",
        }

    def test_update_preserves_id(self):
        created = client.post(
            "/items",
            json={"name": "A"},
        ).json()

        item_id = created["id"]

        updated = client.put(
            f"/items/{item_id}",
            json={"name": "B"},
        ).json()

        assert updated["id"] == item_id

    def test_update_changes_saved_item(self):
        item_id = client.post(
            "/items",
            json={"name": "Старое"},
        ).json()["id"]

        client.put(
            f"/items/{item_id}",
            json={"name": "Новое"},
        )

        resp = client.get(f"/items/{item_id}")

        assert resp.json()["name"] == "Новое"


class TestDeleteItem:
    def test_delete_returns_204(self):
        item_id = client.post(
            "/items",
            json={"name": "Удалить"},
        ).json()["id"]

        resp = client.delete(f"/items/{item_id}")

        assert resp.status_code == 204
        assert resp.text == ""

    def test_delete_actually_removes(self):
        item_id = client.post(
            "/items",
            json={"name": "Исчезнуть"},
        ).json()["id"]

        client.delete(f"/items/{item_id}")

        resp = client.get(f"/items/{item_id}")

        assert resp.status_code == 404

    def test_delete_not_found(self):
        resp = client.delete("/items/999999")

        assert resp.status_code == 404

    def test_delete_twice(self):
        item_id = client.post(
            "/items",
            json={"name": "Дважды"},
        ).json()["id"]

        client.delete(f"/items/{item_id}")
        resp = client.delete(f"/items/{item_id}")

        assert resp.status_code == 404

    def test_ids_dont_shift_after_delete(self):
        id1 = client.post(
            "/items",
            json={"name": "A"},
        ).json()["id"]

        id2 = client.post(
            "/items",
            json={"name": "B"},
        ).json()["id"]

        client.delete(f"/items/{id1}")

        resp = client.get(f"/items/{id2}")

        assert resp.status_code == 200
        assert resp.json()["id"] == id2

    def test_deleted_id_is_not_reused(self):
        first_id = client.post(
            "/items",
            json={"name": "A"},
        ).json()["id"]

        client.delete(f"/items/{first_id}")

        second_id = client.post(
            "/items",
            json={"name": "B"},
        ).json()["id"]

        assert second_id > first_id


class TestDivide:
    def test_divide_ok(self):
        resp = client.get(
            "/divide",
            params={"a": 10, "b": 2},
        )

        assert resp.status_code == 200
        assert resp.json() == {"result": 5.0}

    def test_divide_by_zero(self):
        resp = client.get(
            "/divide",
            params={"a": 10, "b": 0},
        )

        assert resp.status_code == 400
        assert resp.json() == {
            "detail": "Division by zero",
        }

    def test_divide_missing_params(self):
        resp = client.get("/divide")

        assert resp.status_code == 422

    def test_divide_invalid_params(self):
        resp = client.get(
            "/divide",
            params={"a": "text", "b": 2},
        )

        assert resp.status_code == 422


class TestCounter:
    def test_counter_increases(self):
        first_resp = client.get("/items/1/counter")
        second_resp = client.get("/items/1/counter")

        assert first_resp.status_code == 200
        assert second_resp.status_code == 200

        assert first_resp.json() == {"counter": 1}
        assert second_resp.json() == {"counter": 2}

    def test_counter_has_no_race_condition(self):
        request_count = 100

        def increase_counter(_):
            return task.get_counter(1)["counter"]

        with ThreadPoolExecutor(max_workers=20) as executor:
            results = list(
                executor.map(
                    increase_counter,
                    range(request_count),
                )
            )

        assert sorted(results) == list(
            range(1, request_count + 1)
        )
        assert task.COUNTER == request_count


class TestSlowSync:
    def test_slow_sync_returns_correctly(self):
        resp = client.get("/slow-sync")

        assert resp.status_code == 200
        assert resp.json() == {"status": "done"}

    def test_slow_sync_is_async_function(self):
        assert inspect.iscoroutinefunction(task.slow_sync)

    def test_slow_sync_uses_asyncio_sleep(self, monkeypatch):
        sleep_calls = []

        async def fake_sleep(delay):
            sleep_calls.append(delay)

        monkeypatch.setattr(
            task.asyncio,
            "sleep",
            fake_sleep,
        )

        resp = client.get("/slow-sync")

        assert resp.status_code == 200
        assert resp.json() == {"status": "done"}
        assert sleep_calls == [0.5]


class TestErrorResponseFormat:
    def test_error_has_detail(self):
        resp = client.get("/items/999999")
        data = resp.json()

        assert "detail" in data
        assert isinstance(data["detail"], str)