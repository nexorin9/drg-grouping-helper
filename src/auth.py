"""
DRG 分组辅助核查工具 - API 认证与限流模块

提供 API Key 认证、请求限流、请求日志、错误处理中间件
"""

import os
import time
import hashlib
import logging
from typing import Optional, Dict, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
from functools import wraps
import threading

from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp


# ========== 配置 ==========

# API Key 配置（从环境变量或配置读取）
API_KEYS: Dict[str, Dict] = {}  # {api_key: {"name": str, "rate_limit": int, "created_at": datetime}}

# 默认配置
DEFAULT_RATE_LIMIT = 100  # 默认每分钟请求数
DEFAULT_RATE_WINDOW = 60  # 时间窗口（秒）

# 从环境变量加载 API Keys（格式：key1:name,key2:name）
def load_api_keys_from_env():
    """从环境变量加载 API Keys"""
    keys_env = os.getenv("DRG_API_KEYS", "")
    if not keys_env:
        # 如果没有配置，返回默认测试 key
        API_KEYS["test-api-key-drgs"] = {
            "name": "test-user",
            "rate_limit": DEFAULT_RATE_LIMIT,
            "created_at": datetime.now()
        }
        return

    for key_entry in keys_env.split(","):
        if ":" in key_entry:
            key, name = key_entry.strip().split(":", 1)
            if key:
                API_KEYS[key] = {
                    "name": name,
                    "rate_limit": DEFAULT_RATE_LIMIT,
                    "created_at": datetime.now()
                }

load_api_keys_from_env()


# ========== 限流器 ==========

class RateLimiter:
    """基于滑动窗口的限流器"""

    def __init__(self):
        self._requests: Dict[str, list] = defaultdict(list)
        self._lock = threading.Lock()
        self._default_limit = DEFAULT_RATE_LIMIT
        self._window = DEFAULT_RATE_WINDOW

    def _get_client_key(self, request: Request) -> str:
        """获取客户端标识键"""
        # 优先使用 X-Forwarded-For 头（支持代理）
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            # 取第一个 IP（最原始的客户端）
            client_ip = forwarded.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"

        # 如果有 API Key，使用 API Key 作为标识
        api_key = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")
        if api_key and api_key in API_KEYS:
            return f"key:{hashlib.md5(api_key.encode()).hexdigest()[:16]}"

        return f"ip:{client_ip}"

    def _cleanup_old_requests(self, client_key: str, now: float):
        """清理过期的请求记录"""
        cutoff = now - self._window
        self._requests[client_key] = [
            ts for ts in self._requests[client_key]
            if ts > cutoff
        ]

    def is_allowed(self, request: Request) -> Tuple[bool, Dict]:
        """检查请求是否允许"""
        client_key = self._get_client_key(request)
        now = time.time()

        with self._lock:
            # 清理过期记录
            self._cleanup_old_requests(client_key, now)

            # 获取该客户端的限流配置
            api_key = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")
            if api_key and api_key in API_KEYS:
                limit = API_KEYS[api_key].get("rate_limit", self._default_limit)
            else:
                limit = self._default_limit

            # 检查是否超过限制
            current_count = len(self._requests[client_key])

            if current_count >= limit:
                return False, {
                    "limit": limit,
                    "remaining": 0,
                    "reset": int(now + self._window),
                    "retry_after": self._window
                }

            # 记录本次请求
            self._requests[client_key].append(now)

            return True, {
                "limit": limit,
                "remaining": limit - current_count - 1,
                "reset": int(now + self._window)
            }

    def get_client_info(self, request: Request) -> Dict:
        """获取客户端信息"""
        client_key = self._get_client_key(request)
        api_key = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")

        if api_key and api_key in API_KEYS:
            return {
                "type": "api_key",
                "name": API_KEYS[api_key]["name"],
                "client_key": client_key
            }

        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            client_ip = forwarded.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"

        return {
            "type": "ip",
            "ip": client_ip,
            "client_key": client_key
        }


# 全局限流器实例
rate_limiter = RateLimiter()


# ========== 请求日志 ==========

class RequestLogger:
    """请求日志记录器"""

    def __init__(self, log_file: Optional[str] = None):
        self.logger = logging.getLogger("drg_api_requests")
        self.logger.setLevel(logging.INFO)

        # 控制台处理器
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "[%(asctime)s] %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

        # 文件处理器（可选）
        if log_file:
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setLevel(logging.INFO)
            file_handler.setFormatter(formatter)
            self.logger.addHandler(file_handler)

    def log_request(self, request: Request, response_status: int, duration_ms: float, client_info: Dict):
        """记录请求日志"""
        self.logger.info(
            f"{client_info.get('type', 'unknown')} | "
            f"{request.method} {request.url.path} | "
            f"状态: {response_status} | "
            f"耗时: {duration_ms:.2f}ms | "
            f"客户端: {client_info}"
        )


request_logger = RequestLogger()


# ========== 认证依赖 ==========

async def verify_api_key(request: Request) -> str:
    """
    验证 API Key

    从请求头获取 API Key 并验证

    返回：API Key 对应的用户名称

    抛出：HTTPException 如果认证失败
    """
    # 支持两种认证方式
    api_key = request.headers.get("X-API-Key")

    if not api_key:
        # 尝试从 Authorization Bearer Token 获取
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            api_key = auth_header[7:]

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": "未提供 API Key",
                "message": "请在请求头中添加 X-API-Key 或使用 Authorization: Bearer <token>",
                "code": "MISSING_API_KEY"
            }
        )

    if api_key not in API_KEYS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": "无效的 API Key",
                "message": "提供的 API Key 不存在或已失效",
                "code": "INVALID_API_KEY"
            }
        )

    return API_KEYS[api_key]["name"]


def require_api_key():
    """认证依赖工厂"""
    async def dependency(request: Request):
        return await verify_api_key(request)
    return dependency


# ========== 中间件 ==========

class AuthRateLimitMiddleware(BaseHTTPMiddleware):
    """认证与限流中间件"""

    def __init__(self, app: ASGIApp, require_auth: bool = False):
        super().__init__(app)
        self.require_auth = require_auth

    async def dispatch(self, request: Request, call_next):
        start_time = time.time()

        # 获取客户端信息
        client_info = rate_limiter.get_client_info(request)

        # 限流检查（健康检查接口除外）
        if request.url.path not in ["/health", "/", "/docs", "/openapi.json", "/redoc"]:
            allowed, rate_info = rate_limiter.is_allowed(request)

            if not allowed:
                duration_ms = (time.time() - start_time) * 1000
                request_logger.log_request(request, 429, duration_ms, client_info)

                return JSONResponse(
                    status_code=429,
                    content={
                        "error": "请求过于频繁",
                        "message": f"已达到请求限流限制，请稍后再试",
                        "code": "RATE_LIMIT_EXCEEDED",
                        "details": {
                            "limit": rate_info["limit"],
                            "retry_after_seconds": rate_info["retry_after"]
                        }
                    },
                    headers={
                        "X-RateLimit-Limit": str(rate_info["limit"]),
                        "X-RateLimit-Remaining": "0",
                        "X-RateLimit-Reset": str(rate_info["reset"]),
                        "Retry-After": str(rate_info["retry_after"])
                    }
                )

        # 认证检查（如果启用）
        if self.require_auth and request.url.path not in ["/health", "/", "/docs", "/openapi.json", "/redoc"]:
            api_key = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")

            if not api_key:
                duration_ms = (time.time() - start_time) * 1000
                request_logger.log_request(request, 401, duration_ms, client_info)

                return JSONResponse(
                    status_code=401,
                    content={
                        "error": "未提供 API Key",
                        "message": "请在请求头中添加 X-API-Key",
                        "code": "MISSING_API_KEY"
                    }
                )

            if api_key not in API_KEYS:
                duration_ms = (time.time() - start_time) * 1000
                request_logger.log_request(request, 401, duration_ms, client_info)

                return JSONResponse(
                    status_code=401,
                    content={
                        "error": "无效的 API Key",
                        "message": "提供的 API Key 不存在",
                        "code": "INVALID_API_KEY"
                    }
                )

        # 处理请求
        response = await call_next(request)

        # 记录请求日志
        duration_ms = (time.time() - start_time) * 1000
        request_logger.log_request(request, response.status_code, duration_ms, client_info)

        # 添加限流响应头
        if request.url.path not in ["/health", "/", "/docs", "/openapi.json", "/redoc"]:
            allowed, rate_info = rate_limiter.is_allowed(request)
            response.headers["X-RateLimit-Limit"] = str(rate_info["limit"])
            response.headers["X-RateLimit-Remaining"] = str(rate_info["remaining"])
            response.headers["X-RateLimit-Reset"] = str(rate_info["reset"])

        return response


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """统一错误处理中间件"""

    async def dispatch(self, request: Request, call_next):
        try:
            response = await call_next(request)
            return response
        except HTTPException:
            # HTTPException 直接重新抛出（已有正确格式）
            raise
        except Exception as e:
            # 记录错误日志
            logger = logging.getLogger("drg_api_errors")
            logger.error(f"未处理的异常: {type(e).__name__}: {str(e)}", exc_info=True)

            # 返回统一错误格式
            return JSONResponse(
                status_code=500,
                content={
                    "error": "服务器内部错误",
                    "message": "处理请求时发生未知错误，请稍后重试",
                    "code": "INTERNAL_ERROR",
                    "details": str(e) if os.getenv("DEBUG") else None
                }
            )


def setup_middleware(app: ASGIApp, require_auth: bool = False):
    """配置所有中间件"""

    # 错误处理中间件（最外层，先捕获所有异常）
    app.add_middleware(ErrorHandlingMiddleware)

    # 认证与限流中间件
    app.add_middleware(AuthRateLimitMiddleware, require_auth=require_auth)
