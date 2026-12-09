import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.exceptions import ProblemException
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import PublicUserResponse, UserProfileUpdate, UserResponse

router = APIRouter(prefix="/api/v1", tags=["Users"])


@router.get("/users/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def get_my_profile(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch("/users/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def update_my_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    updates = payload.model_dump(exclude_unset=True)
    if "full_name" in updates and updates["full_name"] is not None:
        current_user.full_name = updates["full_name"].strip()
    if "headline" in updates:
        current_user.headline = updates["headline"]
    if "bio" in updates:
        current_user.bio = updates["bio"]
    if "avatar_url" in updates:
        current_user.avatar_url = updates["avatar_url"]

    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.get(
    "/internal/users/{user_id}",
    response_model=PublicUserResponse,
    status_code=status.HTTP_200_OK,
)
async def get_internal_public_user(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> PublicUserResponse:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise ProblemException(
            status_code=status.HTTP_404_NOT_FOUND,
            title="Not Found",
            detail=f"User {user_id} was not found.",
        )
    return PublicUserResponse.model_validate(user)
