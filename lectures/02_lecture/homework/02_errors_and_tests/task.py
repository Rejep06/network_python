"""
02_errors_and_tests — чиним и тестируем 🛠️

В app.py лежит сломанное FastAPI-приложение. Найдите и исправьте ВСЕ проблемы.

Задача А: Исправить приложение (task.py)
    Скопируйте app.py сюда и исправьте все ошибки.
    Внимание: tests будут проверять ВАШУ реализацию, не оригинальный app.py.

    Чего ждут тесты:
        ✓ POST /items → 201 Created
        ✓ GET  /items/{id} → 200 или 404
        ✓ PUT  /items/{id} → 200 или 404
        ✓ DELETE /items/{id} → 204 или 404
        ✓ GET  /divide?a=10&b=0 → 400 (не 500!)
        ✓ GET  /items/{id}/counter → race condition отсутствует
        ✓ GET  /slow-sync → async def + await asyncio.sleep
        ✓ DELETE возвращает правильный статус (204)

Задача Б: Написать тесты в test_errors.py
    Покрыть все эндпоинты.
"""

import asyncio
from threading import Lock
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel

app = FastAPI()

ITEMS: dict[int, dict] = {}
NEXT_ID = 1
COUNTER = 0
COUNTER_LOCK = Lock()
ITEMS_LOCK = Lock()


class ItemCreate(BaseModel):
    name: str


class ItemUpdate(BaseModel):
    name: str = ""


@app.get("/items")
def list_items():
    """Возвращает список всех элементов."""

    with ITEMS_LOCK:
        items = [item.copy() for item in ITEMS.values()]

    return {"items": items}


@app.get("/items/{item_id}")
def get_item(item_id: int):
    """Возвращает элемент по его идентификатору."""

    with ITEMS_LOCK:
        item = ITEMS.get(item_id)

        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Item not found",
            )

        return item.copy()


@app.post("/items", status_code=201)
def create_item(item: ItemCreate):
    """Создаёт новый элемент."""

    global NEXT_ID

    with ITEMS_LOCK:
        new_id = NEXT_ID
        NEXT_ID += 1

        ITEMS[new_id] = {
            "id": new_id,
            "name": item.name,
        }

    return {"id": new_id}


@app.get("/items/{item_id}/counter")
def get_counter(item_id: int):
    """Увеличивает общий потокобезопасный счётчик."""

    global COUNTER

    with COUNTER_LOCK:
        COUNTER += 1
        current_counter = COUNTER

    return {"counter": current_counter}


@app.put("/items/{item_id}")
def update_item(item_id: int, update: ItemUpdate):
    """Полностью обновляет существующий элемент."""

    with ITEMS_LOCK:
        if item_id not in ITEMS:
            raise HTTPException(
                status_code=404,
                detail="Item not found",
            )

        updated_item = {
            "id": item_id,
            "name": update.name,
        }

        ITEMS[item_id] = updated_item

        return updated_item.copy()


@app.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int):
    """Удаляет элемент и возвращает пустой ответ."""

    with ITEMS_LOCK:
        if item_id not in ITEMS:
            raise HTTPException(
                status_code=404,
                detail="Item not found",
            )

        del ITEMS[item_id]

    return Response(status_code=204)


@app.get("/divide")
def divide(a: int, b: int):
    """Делит число a на число b."""

    if b == 0:
        raise HTTPException(
            status_code=400,
            detail="Division by zero",
        )

    return {"result": a / b}


@app.get("/slow-sync")
async def slow_sync():
    """Имитирует долгую операцию, не блокируя event loop."""

    await asyncio.sleep(0.5)

    return {"status": "done"}