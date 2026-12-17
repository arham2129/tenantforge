import asyncio, os
from sqlalchemy import create_engine
from app.settings import url
from app.delivery import lifespan_for


async def main():
    os.environ.pop("TF_API_ONLY", None)
    async with lifespan_for(create_engine(url(), pool_pre_ping=True))(None):
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
