from contextlib import asynccontextmanager
import logging
import os
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.database import DEFAULT_DATABASE, ROOT, setup_database
from backend.models import Base
from backend.pilot_data import seed_pilot
from backend.routers import deals, economics, matches, pilot, pipeline, underwriting
from backend.seed_data import REGISTRY_RECORDS, seed
from backend.services.rera_adapter import RegistryAdapter, SimulatedRegistry

logger = logging.getLogger('uvicorn.error')
FRONTEND = ROOT / 'frontend'


def create_app(database_url: str | None = None, registry: RegistryAdapter | None = None):
    @asynccontextmanager
    async def lifespan(application):
        engine = None
        try:
            try:
                engine, session_factory = setup_database(database_url or os.getenv('DATABASE_URL') or DEFAULT_DATABASE)
                Base.metadata.create_all(engine)
                with session_factory() as session:
                    seed(session)
                    seed_pilot(session)
            except Exception as exc:
                logger.error('FlipPro startup failed error_type=%s', type(exc).__name__)
                raise RuntimeError('FlipPro startup failed. Check the configured database.') from None
            application.state.session_factory = session_factory
            application.state.registry = registry if registry is not None else SimulatedRegistry(REGISTRY_RECORDS)
            logger.info('FlipPro database initialized')
            yield
        finally:
            if engine is not None:
                engine.dispose()

    application = FastAPI(title='FlipPro India', version='1.0.0', lifespan=lifespan, docs_url=None, redoc_url=None)

    @application.middleware('http')
    async def request_boundary(request: Request, call_next):
        request_id = uuid4().hex
        request.state.request_id = request_id
        origin = request.headers.get('origin')
        local_origin = f'{request.url.scheme}://{request.url.netloc}'
        if request.method in {'POST', 'PATCH', 'PUT', 'DELETE'} and (
            request.headers.get('sec-fetch-site') == 'cross-site' or (origin and origin != local_origin)
        ):
            response = JSONResponse(status_code=403, content={'detail': 'Cross-origin write denied.'})
        else:
            try:
                response = await call_next(request)
            except Exception as exc:
                logger.error('Request failed request_id=%s method=%s error_type=%s', request_id, request.method, type(exc).__name__)
                response = JSONResponse(status_code=500, content={'detail': 'The request could not be completed.', 'request_id': request_id})
        response.headers['X-Request-ID'] = request_id
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                       "img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; "
                                                       "base-uri 'none'; form-action 'self'")
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        detail = [{'loc': [*entry['loc'][:-1], 'field'] if entry['type'] == 'extra_forbidden' else entry['loc'],
                   'msg': entry['msg'], 'type': entry['type']} for entry in error.errors()]
        return JSONResponse(status_code=422, content={'detail': detail, 'request_id': request.state.request_id})

    @application.get('/', include_in_schema=False)
    def home():
        return FileResponse(FRONTEND / 'index.html')

    for module in (deals, underwriting, matches, pipeline, economics, pilot):
        application.include_router(module.router)
    application.mount('/assets', StaticFiles(directory=FRONTEND), name='assets')
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', '[::1]'], www_redirect=False)
    return application


app = create_app()


if __name__ == '__main__':
    import uvicorn

    uvicorn.run(app, host='127.0.0.1', port=8000, access_log=False)
