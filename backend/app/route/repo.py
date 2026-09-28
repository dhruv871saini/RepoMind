import logging
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import Repository
from app.db.postgres import get_db
from app.service.clone import has_linked_worktrees

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/repo", tags=["repo"])


@router.get("/")
def get_repositories(db: Session = Depends(get_db)):
    try:
        data = db.query(Repository).all()
        return {"data": data}
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to fetch repositories")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch repositories",
        ) from exc


@router.get("/{repo_id}")
def get_repository(repo_id: UUID, db: Session = Depends(get_db)):
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )
    return {
        "id": str(repo.id),
        "repo_url": repo.repo_url,
        "repo_name": repo.repo_name,
        "repo_path": repo.repo_path,
        "last_commit_sha": repo.last_commit_sha,
        "status": repo.status,
        "file_count": repo.file_count,
        "chunk_count": repo.chunk_count,
    }


@router.delete("/{repo_id}")
def delete_repository(repo_id: UUID, db: Session = Depends(get_db)):
    try:
        repo = db.query(Repository).filter(Repository.id == repo_id).first()
        if repo is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Repository not found",
            )
        if repo.repo_path and Path(repo.repo_path).exists() and has_linked_worktrees(Path(repo.repo_path)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot delete repository while git worktrees exist",
            )

        result = db.execute(
            delete(Repository).where(Repository.id == repo_id)
        )
        if result.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Repository not found",
            )

        db.commit()
        return {
            "message": "Repository deleted successfully",
            "id": str(repo_id),
        }
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to delete repository %s", repo_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete repository",
        ) from exc
