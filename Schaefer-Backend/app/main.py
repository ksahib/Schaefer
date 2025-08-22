# import builtins
# import subprocess
# import sys

# # --- Auto-install missing packages ---
# _original_import = builtins.__import__
# SKIP_AUTO_INSTALL = {"builtins", "compression", "pkg_resources"}

# def auto_pip_import(name, globals=None, locals=None, fromlist=(), level=0):
#     if name in SKIP_AUTO_INSTALL:
#         return __import__(name)
#     try:
#         return _original_import(name, globals, locals, fromlist, level)
#     except ModuleNotFoundError:
#         print(f"Module '{name}' not found. Installing via pip...")
#         subprocess.check_call([sys.executable, "-m", "pip", "install", name])
#         return _original_import(name, globals, locals, fromlist, level)


# builtins.__import__ = auto_pip_import


from fastapi import FastAPI
from app.api.routes.chat import router as chat_router
from app.api.routes.check import router as check_router
from app.api.routes.accompaniment import router as accompaniment_router  # New import
from fastapi.openapi.utils import get_openapi
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Your API",
    version="0.1.0",
    openapi_version="3.0.3",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # change to ["http://localhost:3000"] for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
        description=app.description,
    )
    openapi_schema["openapi"] = "3.0.3"
    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi

# Include all routers
app.include_router(chat_router, prefix="/chat", tags=["chat"])
app.include_router(check_router, prefix="/analyse-midi-json", tags=["midi"])
app.include_router(accompaniment_router, prefix="/accompaniment", tags=["midi"])  