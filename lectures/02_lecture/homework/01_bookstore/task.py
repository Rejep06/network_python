"""
01_bookstore — CRUD API для книжного магазина 📚

Спроектируйте REST API для управления каталогом книг.

Спецификация эндпоинтов (ничего не менять — тесты завязаны на них):

    GET    /books              — список книг (с опциональной фильтрацией)
    GET    /books/{id}         — одна книга по id
    POST   /books              — создать книгу
    PUT    /books/{id}         — полностью обновить книгу
    DELETE /books/{id}         — удалить книгу
    GET    /books/search       — поиск книг по названию или автору

    # Дополнительно — категории
    GET    /categories         — список категорий
    POST   /categories         — создать категорию

Требования к реализации:
    1. Используйте FastAPI + Pydantic
    2. Храните данные в памяти (глобальный список/словарь)
    3. Правильные HTTP-статусы:
        - 200 — успешный GET, PUT
        - 201 — успешный POST
        - 204 — успешный DELETE
        - 404 — ресурс не найден
        - 409 — конфликт (например, дубликат)
        - 422 — невалидные данные (Pydantic сам это делает)
    4. Валидация полей через Pydantic Field:
        - title:  не пустой, до 100 символов
        - author: не пустой, до 100 символов
        - year:   ≥ 0, до 2025
        - isbn:   строка 10 или 13 цифр (978-5-xxx...)
        - price:  > 0
        - category_id: опционально, ссылка на категорию
    5. Кастомная обработка ошибок:
        - BookNotFoundException → 404 c {"detail": "Book not found", "code": "NOT_FOUND"}
        - DuplicateIsbnException → 409 c {"detail": "...", "code": "DUPLICATE_ISBN"}
    6. Поиск /books/search?query=... — ищет по title и author (case-insensitive)
    7. Фильтрация GET /books?category_id=N&year=2024
"""

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from typing import Optional

# ═══════════════════════════════════════════════════════════
# МОДЕЛИ
# ═══════════════════════════════════════════════════════════


class Category(BaseModel):
    """Доменная модель категории. Возвращается в ответах."""

    id: int
    name: str = Field(min_length=1, max_length=50)


class CategoryCreate(BaseModel):
    """Модель для создания категории (без id, лишние поля запрещены)."""

    name: str = Field(min_length=1, max_length=50)

    model_config = {"extra": "forbid"}

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Category name must not be empty")

        return value


class Book(BaseModel):
    """Доменная модель книги. Возвращается в ответах GET/PUT."""

    id: int
    title: str = Field(min_length=1, max_length=100)
    author: str = Field(min_length=1, max_length=100)
    year: int = Field(ge=0, le=2025)
    isbn: str
    price: float = Field(gt=0)
    category_id: Optional[int] = None


class BookCreate(BaseModel):
    """Модель для создания/обновления книги (без id — сервер сгенерирует)."""

    title: str = Field(min_length=1, max_length=100)
    author: str = Field(min_length=1, max_length=100)
    year: int = Field(ge=0, le=2025)
    isbn: str
    price: float = Field(gt=0)
    category_id: Optional[int] = None

    model_config = {"extra": "forbid"}

    @field_validator("title", "author")
    @classmethod
    def validate_text_fields(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Field must not be empty")

        return value

    @field_validator("isbn")
    @classmethod
    def validate_isbn(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("ISBN must contain only digits")

        if len(value) not in (10, 13):
            raise ValueError("ISBN must contain 10 or 13 digits")

        return value


# ═══════════════════════════════════════════════════════════
# ИСКЛЮЧЕНИЯ
# ═══════════════════════════════════════════════════════════


class BookNotFoundException(HTTPException):
    """404 — книга не найдена."""

    def __init__(self):
        super().__init__(
            status_code=404,
            detail="Book not found",
        )


class DuplicateIsbnException(HTTPException):
    """409 — ISBN уже существует."""

    def __init__(self):
        super().__init__(
            status_code=409,
            detail="Book with this ISBN already exists",
        )


# ═══════════════════════════════════════════════════════════
# ПРИЛОЖЕНИЕ
# ═══════════════════════════════════════════════════════════

app = FastAPI(title="Bookstore API")

# Хранилище
BOOKS: list[dict] = []
CATEGORIES: list[dict] = []


# ═══════════════════════════════════════════════════════════
# ОБРАБОТЧИКИ ИСКЛЮЧЕНИЙ
# ═══════════════════════════════════════════════════════════


@app.exception_handler(BookNotFoundException)
async def book_not_found_handler(
    request: Request,
    exception: BookNotFoundException,
):
    return JSONResponse(
        status_code=404,
        content={
            "detail": "Book not found",
            "code": "NOT_FOUND",
        },
    )


@app.exception_handler(DuplicateIsbnException)
async def duplicate_isbn_handler(
    request: Request,
    exception: DuplicateIsbnException,
):
    return JSONResponse(
        status_code=409,
        content={
            "detail": "Book with this ISBN already exists",
            "code": "DUPLICATE_ISBN",
        },
    )


# ═══════════════════════════════════════════════════════════
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ═══════════════════════════════════════════════════════════


def find_book_index(book_id: int) -> int:
    """Возвращает индекс книги или выбрасывает исключение."""

    for index in range(len(BOOKS)):
        if BOOKS[index]["id"] == book_id:
            return index

    raise BookNotFoundException()


def category_exists(category_id: int) -> bool:
    """Проверяет существование категории."""

    for category in CATEGORIES:
        if category["id"] == category_id:
            return True

    return False


def validate_category(category_id: Optional[int]) -> None:
    """Проверяет ссылку книги на категорию."""

    if category_id is not None and not category_exists(category_id):
        raise HTTPException(
            status_code=404,
            detail="Category not found",
        )


def isbn_exists(isbn: str, ignored_book_id: Optional[int] = None) -> bool:
    """Проверяет уникальность ISBN."""

    for book in BOOKS:
        if book["isbn"] != isbn:
            continue

        if ignored_book_id is None or book["id"] != ignored_book_id:
            return True

    return False


# ═══════════════════════════════════════════════════════════
# КАТЕГОРИИ
# ═══════════════════════════════════════════════════════════


@app.get("/categories", response_model=list[Category])
def list_categories():
    """GET /categories — список всех категорий."""

    return CATEGORIES


@app.post("/categories", status_code=201, response_model=Category)
def create_category(category: CategoryCreate):
    """POST /categories — создать категорию."""

    normalized_name = category.name.casefold()

    for saved_category in CATEGORIES:
        if saved_category["name"].casefold() == normalized_name:
            raise HTTPException(
                status_code=409,
                detail="Category already exists",
            )

    category_id = max(
        (saved_category["id"] for saved_category in CATEGORIES),
        default=0,
    ) + 1

    new_category = {
        "id": category_id,
        "name": category.name,
    }

    CATEGORIES.append(new_category)

    return new_category


# ═══════════════════════════════════════════════════════════
# CRUD КНИГ
# ═══════════════════════════════════════════════════════════


@app.get("/books", response_model=list[Book])
def list_books(
    category_id: Optional[int] = None,
    year: Optional[int] = None,
):
    """GET /books — список книг с опциональной фильтрацией."""

    result = BOOKS

    if category_id is not None:
        result = [
            book
            for book in result
            if book["category_id"] == category_id
        ]

    if year is not None:
        result = [
            book
            for book in result
            if book["year"] == year
        ]

    return result


@app.get("/books/search", response_model=list[Book])
def search_books(query: str):
    """GET /books/search — поиск по названию и автору."""

    normalized_query = query.casefold().strip()

    return [
        book
        for book in BOOKS
        if normalized_query in book["title"].casefold()
        or normalized_query in book["author"].casefold()
    ]


@app.get("/books/{book_id}", response_model=Book)
def get_book(book_id: int):
    """GET /books/{id} — одна книга."""

    book_index = find_book_index(book_id)

    return BOOKS[book_index]


@app.post("/books", status_code=201, response_model=Book)
def create_book(book: BookCreate):
    """POST /books — создать книгу."""

    if isbn_exists(book.isbn):
        raise DuplicateIsbnException()

    validate_category(book.category_id)

    book_id = max(
        (saved_book["id"] for saved_book in BOOKS),
        default=0,
    ) + 1

    new_book = {
        "id": book_id,
        **book.model_dump(),
    }

    BOOKS.append(new_book)

    return new_book


@app.put("/books/{book_id}", response_model=Book)
def update_book(book_id: int, book: BookCreate):
    """PUT /books/{id} — полностью обновить книгу."""

    book_index = find_book_index(book_id)

    if isbn_exists(book.isbn, ignored_book_id=book_id):
        raise DuplicateIsbnException()

    validate_category(book.category_id)

    updated_book = {
        "id": book_id,
        **book.model_dump(),
    }

    BOOKS[book_index] = updated_book

    return updated_book


@app.delete("/books/{book_id}", status_code=204)
def delete_book(book_id: int):
    """DELETE /books/{id} — удалить книгу."""

    book_index = find_book_index(book_id)
    BOOKS.pop(book_index)

    return Response(status_code=204)