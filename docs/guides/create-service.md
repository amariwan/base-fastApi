# Creating a Business Service

This guide builds a small but complete `notes` service using the repository's real registration mechanism. It uses no database, so it runs immediately.

The normative architecture guide is [src/app/services/README.md](../../src/app/services/README.md).

## 1. Choose the responsibility

A service owns one business capability. For `notes`:

- **Domain:** a note has an identity, a non-empty title, and a body.
- **Application:** create a note, fetch a note.
- **Infrastructure:** an in-memory repository for this example (swap in SQLAlchemy later).
- **API:** HTTP schemas and routes.
- **Integration:** register the router with the application.

## 2. Create the structure

```text
src/app/services/notes/
├── __init__.py
├── integration.py
├── bootstrap.py
├── api/
│   ├── __init__.py
│   ├── router.py
│   └── schemas.py
├── application/
│   ├── __init__.py
│   ├── ports.py
│   └── use_cases.py
├── domain/
│   ├── __init__.py
│   └── note.py
├── infrastructure/
│   ├── __init__.py
│   └── repository.py
└── tests/
    ├── __init__.py
    └── test_create_note.py
```

Only create the layers the service needs. A service without persistence has no repository; a service without HTTP has no API layer.

## 3. Domain

```python
# domain/note.py
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Note:
    note_id: str
    title: str
    body: str

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("A note requires a non-empty title")
```

No FastAPI, SQLAlchemy, or Core imports. The invariant is enforced by the model itself.

## 4. Application

```python
# application/ports.py
from typing import Protocol

from ..domain.note import Note


class NoteRepository(Protocol):
    async def save(self, note: Note) -> None: ...

    async def get(self, note_id: str) -> Note | None: ...

    async def list_all(self) -> list[Note]: ...
```

```python
# application/use_cases.py
from dataclasses import dataclass
from uuid import uuid4

from ..domain.note import Note
from .ports import NoteRepository


class NoteNotFoundError(LookupError):
    def __init__(self, note_id: str) -> None:
        super().__init__(note_id)
        self.note_id = note_id


@dataclass(frozen=True)
class CreateNoteInput:
    title: str
    body: str = ""


class CreateNote:
    def __init__(self, repository: NoteRepository) -> None:
        self._repository = repository

    async def execute(self, data: CreateNoteInput) -> Note:
        note = Note(note_id=str(uuid4()), title=data.title, body=data.body)
        await self._repository.save(note)
        return note


class GetNote:
    def __init__(self, repository: NoteRepository) -> None:
        self._repository = repository

    async def execute(self, note_id: str) -> Note:
        note = await self._repository.get(note_id)
        if note is None:
            raise NoteNotFoundError(note_id)
        return note
```

The use cases know only the port. They do not raise `HTTPException`; the API layer translates `NoteNotFoundError`.

## 5. Infrastructure

```python
# infrastructure/repository.py
from ..application.ports import NoteRepository
from ..domain.note import Note


class InMemoryNoteRepository(NoteRepository):
    """Process-local adapter for development and tests.

    Replace with a SQLAlchemy repository implementing the same port when the
    service needs persistence.
    """

    def __init__(self) -> None:
        self._notes: dict[str, Note] = {}

    async def save(self, note: Note) -> None:
        self._notes[note.note_id] = note

    async def get(self, note_id: str) -> Note | None:
        return self._notes.get(note_id)

    async def list_all(self) -> list[Note]:
        return list(self._notes.values())
```

## 6. Composition

```python
# bootstrap.py
from functools import lru_cache

from .application.use_cases import CreateNote, GetNote
from .infrastructure.repository import InMemoryNoteRepository


@lru_cache(maxsize=1)
def get_repository() -> InMemoryNoteRepository:
    return InMemoryNoteRepository()


def get_create_note() -> CreateNote:
    return CreateNote(get_repository())


def get_get_note() -> GetNote:
    return GetNote(get_repository())
```

This is the service's composition root. The application layer never imports `InMemoryNoteRepository`.

## 7. API adapter

```python
# api/schemas.py
from pydantic import BaseModel, ConfigDict, Field


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=10_000)


class NoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    note_id: str
    title: str
    body: str
```

```python
# api/router.py
from fastapi import APIRouter, Depends, HTTPException, status

from ..application.use_cases import CreateNote, CreateNoteInput, GetNote, NoteNotFoundError
from ..bootstrap import get_create_note, get_get_note
from .schemas import NoteCreate, NoteRead

router = APIRouter(prefix="/notes", tags=["notes"])


@router.post("", response_model=NoteRead, status_code=status.HTTP_201_CREATED)
async def create_note(
    payload: NoteCreate,
    use_case: CreateNote = Depends(get_create_note),
) -> NoteRead:
    note = await use_case.execute(CreateNoteInput(title=payload.title, body=payload.body))
    return NoteRead.model_validate(note)


@router.get("/{note_id}", response_model=NoteRead)
async def read_note(
    note_id: str,
    use_case: GetNote = Depends(get_get_note),
) -> NoteRead:
    try:
        note = await use_case.execute(note_id)
    except NoteNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found") from exc
    return NoteRead.model_validate(note)
```

Add authorization where the business requires it:

```python
from app.core.core_auth import require_read, require_write

@router.post("", dependencies=[Depends(require_write)], ...)
@router.get("/{note_id}", dependencies=[Depends(require_read)], ...)
```

See [Security](../reference/security.md) before relying on role guards; role lists must be configured.

## 8. Register the service

```python
# integration.py
from app.core.core_extensions import ServiceRegistration

from .api.router import router


def register_service() -> ServiceRegistration:
    return ServiceRegistration(
        name="notes",
        routers=[router],
        # startup_hooks=[...],
        # shutdown_hooks=[...],
        # runtime_config_hook=lambda: {"notes": {"backend": "memory"}},
    )
```

The loader finds `src/app/services/notes/integration.py` automatically at application creation. The router is mounted under `API_PREFIX` because `use_api_prefix` defaults to `True`. With the default prefix, the endpoints become:

- `POST /api/notes`
- `GET /api/notes/{note_id}`

They also appear in the OpenAPI schema at `/api/openapi.json`.

## 9. Test the business behavior

```python
# tests/test_create_note.py
from ..application.use_cases import CreateNote, CreateNoteInput, GetNote, NoteNotFoundError
from ..infrastructure.repository import InMemoryNoteRepository

import pytest


@pytest.mark.asyncio
async def test_create_and_read_note() -> None:
    repository = InMemoryNoteRepository()
    created = await CreateNote(repository).execute(CreateNoteInput(title="First", body="Hello"))

    fetched = await GetNote(repository).execute(created.note_id)

    assert fetched == created


@pytest.mark.asyncio
async def test_missing_note_raises() -> None:
    with pytest.raises(NoteNotFoundError):
        await GetNote(InMemoryNoteRepository()).execute("missing")
```

Run it:

```bash
uv run pytest src/app/services/notes -q
```

`tests/conftest.py` only assigns markers to tests under `tests/`, so run co-located service tests by path (or `just test src/app/services/notes`).

## 10. Verify the integration

```bash
just dev
curl -sS -X POST http://127.0.0.1:5000/api/notes \
  -H 'content-type: application/json' \
  -d '{"title":"First note","body":"Hello"}'
```

Then check `/api/docs` and `/health`: the readiness payload includes a `service.notes` entry.

## Checklist

- [ ] Business responsibility is clear and owned by one service.
- [ ] Domain has no framework or infrastructure imports.
- [ ] Application defines ports and does not import adapters.
- [ ] Infrastructure implements ports and reuses Core infrastructure.
- [ ] API maps HTTP to application inputs and application errors to HTTP.
- [ ] `integration.py` registers routers and lifecycle hooks.
- [ ] Tests cover invariants, use cases, and the HTTP contract where relevant.
- [ ] `just lint`, `just pyright`, and relevant tests pass.
