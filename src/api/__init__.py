"""FastAPI 异步服务模块 - 提供 REST API 接口"""

import logging
import os
from typing import Dict, List, Optional, Any
from datetime import datetime

try:
    from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse, HTMLResponse
    from pydantic import BaseModel, Field
    import uvicorn
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False

from ..knowledge_graph import DrugContraindicationGraph
from ..detection_engine import MutualExclusionDetector
from ..history_tracker import HistoryTracker
from ..rule_config_loader import RuleConfigLoader
from ..exceptions import PharmacyGraphError

logger = logging.getLogger(__name__)


# Pydantic 模型定义
class DetectionRequest(BaseModel):
    """冲突检测请求"""
    orders: List[Dict[str, Any]] = Field(..., description="医嘱列表")
    rules_path: Optional[str] = Field(None, description="规则文件路径")
    return_summary: bool = Field(True, description="是否返回汇总")


class ConflictResponse(BaseModel):
    """冲突响应"""
    order_id: str
    conflict_type: str
    severity: str
    description: str
    drug_code: str
    drug_name: Optional[str] = None


class GraphStatsResponse(BaseModel):
    """图谱统计响应"""
    drug_nodes: int
    diagnosis_nodes: int
    test_nodes: int
    total_edges: int


class TrendRequest(BaseModel):
    """趋势查询请求"""
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    department: Optional[str] = None


class RuleAddRequest(BaseModel):
    """添加规则请求"""
    rule: Dict[str, Any]


# 全局变量
_app: Optional[Any] = None
_graph: Optional[DrugContraindicationGraph] = None
_detector: Optional[MutualExclusionDetector] = None
_history_tracker: Optional[HistoryTracker] = None
_rule_loader: Optional[RuleConfigLoader] = None


def create_app(
    rules_path: str = "data/drug_contraindication_rules.json",
    db_path: str = "data/history.db"
) -> Any:
    """创建 FastAPI 应用实例"""
    global _app, _graph, _detector, _history_tracker, _rule_loader

    if not FASTAPI_AVAILABLE:
        raise ImportError("FastAPI 未安装。请运行: pip install fastapi uvicorn")

    _app = FastAPI(
        title="药房互斥知识图谱检测引擎",
        description="提供冲突检测、图谱统计、历史趋势等 REST API 接口",
        version="1.0.0"
    )

    # 添加 CORS 中间件
    _app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 初始化组件
    _graph = DrugContraindicationGraph()
    if os.path.exists(rules_path):
        try:
            _graph.load_rules_from_json(rules_path)
            logger.info(f"成功加载规则: {rules_path}")
        except Exception as e:
            logger.warning(f"加载规则失败: {e}")

    _detector = MutualExclusionDetector(_graph)
    _history_tracker = HistoryTracker(db_path)
    _rule_loader = RuleConfigLoader(rules_path)

    # 注册路由
    @_app.get("/")
    async def root():
        return {"message": "药房互斥知识图谱检测引擎 API", "version": "1.0.0"}

    @_app.get("/health")
    async def health_check():
        return {"status": "healthy", "timestamp": datetime.now().isoformat()}

    @_app.post("/detect", response_model=Dict[str, Any])
    async def detect_conflicts(request: DetectionRequest):
        """冲突检测接口"""
        try:
            if request.rules_path and os.path.exists(request.rules_path):
                _graph.load_rules_from_json(request.rules_path)
                _detector = MutualExclusionDetector(_graph)

            conflicts = []
            for order in request.orders:
                order_conflicts = _detector.detect_order_conflicts(order)
                for conflict in order_conflicts:
                    conflicts.append({
                        'order_id': order.get('order_id', 'unknown'),
                        'drug_code': order.get('drug_code', ''),
                        'drug_name': order.get('drug_name', ''),
                        'conflict_type': conflict.get('type', ''),
                        'severity': conflict.get('severity', 'medium'),
                        'description': conflict.get('description', '')
                    })

                    # 记录到历史
                    try:
                        _history_tracker.record_detection({
                            'timestamp': datetime.now().isoformat(),
                            'order_id': order.get('order_id', 'unknown'),
                            'patient_id': order.get('patient_id', ''),
                            'department': order.get('department', ''),
                            'doctor': order.get('doctor', ''),
                            'drug_code': order.get('drug_code', ''),
                            'drug_name': order.get('drug_name', ''),
                            'conflict_type': conflict.get('type', ''),
                            'severity': conflict.get('severity', 'medium'),
                            'description': conflict.get('description', ''),
                            'rule_id': ''
                        })
                    except Exception:
                        pass  # 历史记录失败不影响检测

            if request.return_summary:
                summary = _detector.get_conflict_summary()
                return {
                    'total_conflicts': len(conflicts),
                    'conflicts': conflicts,
                    'summary': summary
                }
            return {'conflicts': conflicts}

        except PharmacyGraphError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            logger.error(f"检测失败: {e}")
            raise HTTPException(status_code=500, detail=str(e))

    @_app.get("/graph/stats", response_model=GraphStatsResponse)
    async def get_graph_stats():
        """图谱统计接口"""
        if not _graph:
            raise HTTPException(status_code=503, detail="图谱未初始化")

        stats = _graph.get_graph_stats()
        return GraphStatsResponse(**stats)

    @_app.get("/history/trend")
    async def get_trend(
        start_date: Optional[str] = Query(None, description="开始日期 YYYY-MM-DD"),
        end_date: Optional[str] = Query(None, description="结束日期 YYYY-MM-DD"),
        department: Optional[str] = Query(None, description="科室过滤")
    ):
        """历史趋势接口"""
        if not _history_tracker:
            raise HTTPException(status_code=503, detail="历史追踪未初始化")

        report = _history_tracker.get_trend_report(start_date, end_date, department)
        return report

    @_app.get("/history/department")
    async def get_department_stats(
        start_date: Optional[str] = Query(None),
        end_date: Optional[str] = Query(None)
    ):
        """科室维度统计接口"""
        if not _history_tracker:
            raise HTTPException(status_code=503, detail="历史追踪未初始化")

        stats = _history_tracker.get_department_stats(start_date, end_date)
        return {'departments': stats}

    @_app.get("/history/drug")
    async def get_drug_stats(
        start_date: Optional[str] = Query(None),
        end_date: Optional[str] = Query(None)
    ):
        """药品维度统计接口"""
        if not _history_tracker:
            raise HTTPException(status_code=503, detail="历史追踪未初始化")

        stats = _history_tracker.get_drug_stats(start_date, end_date)
        return {'drugs': stats}

    @_app.get("/history/hotspots")
    async def get_hotspots(days: int = Query(7, ge=1, le=90)):
        """冲突热点接口"""
        if not _history_tracker:
            raise HTTPException(status_code=503, detail="历史追踪未初始化")

        hotspots = _history_tracker.get_conflict_hotspots(days)
        return hotspots

    @_app.get("/rules")
    async def list_rules():
        """规则列表接口"""
        if not _rule_loader:
            return {'rules': []}

        rules = _rule_loader.get_all_rules()
        count = _rule_loader.get_rule_count()
        return {
            'rules': rules,
            'count': count
        }

    @_app.post("/rules/add")
    async def add_rule(request: RuleAddRequest):
        """添加规则接口"""
        if not _rule_loader:
            raise HTTPException(status_code=503, detail="规则加载器未初始化")

        try:
            success = _rule_loader.add_custom_rule(request.rule)
            if success:
                # 重新加载图谱
                if _graph and _rule_loader.config_path:
                    try:
                        _graph.load_rules_from_json(_rule_loader.config_path)
                        _detector = MutualExclusionDetector(_graph)
                    except Exception:
                        pass
                return {'success': True, 'message': '规则添加成功'}
            return {'success': False, 'message': '规则添加失败'}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    @_app.get("/rules/count")
    async def get_rule_count():
        """规则统计接口"""
        if not _rule_loader:
            return {'total': 0, 'drug_diagnosis': 0, 'drug_drug': 0, 'drug_test': 0}

        count = _rule_loader.get_rule_count()
        return count

    @_app.post("/history/resolve/{record_id}")
    async def resolve_conflict(record_id: int, resolved_by: str = "api"):
        """标记冲突为已解决"""
        if not _history_tracker:
            raise HTTPException(status_code=503, detail="历史追踪未初始化")

        success = _history_tracker.resolve_conflict(record_id, resolved_by)
        if success:
            return {'success': True, 'message': f'冲突 {record_id} 已标记为已解决'}
        return {'success': False, 'message': f'冲突 {record_id} 未找到或已解决'}

    @_app.get("/unresolved")
    async def get_unresolved(limit: int = Query(100, ge=1, le=1000)):
        """获取未解决冲突列表"""
        if not _history_tracker:
            raise HTTPException(status_code=503, detail="历史追踪未初始化")

        conflicts = _history_tracker.get_unresolved_conflicts(limit)
        return {'unresolved': conflicts, 'count': len(conflicts)}

    @_app.get("/api/docs")
    async def api_docs():
        """API 文档"""
        return HTMLResponse(content="""
        <html>
        <head><title>药房互斥知识图谱检测引擎 API</title></head>
        <body>
            <h1>药房互斥知识图谱检测引擎 API</h1>
            <ul>
                <li><a href="/docs">Swagger UI</a></li>
                <li><a href="/redoc">ReDoc</a></li>
            </ul>
            <h2>主要接口</h2>
            <ul>
                <li>POST /detect - 冲突检测</li>
                <li>GET /graph/stats - 图谱统计</li>
                <li>GET /history/trend - 历史趋势</li>
                <li>GET /history/department - 科室统计</li>
                <li>GET /history/drug - 药品统计</li>
                <li>GET /rules - 规则列表</li>
                <li>POST /rules/add - 添加规则</li>
            </ul>
        </body>
        </html>
        """)

    return _app


def run_server(
    host: str = "0.0.0.0",
    port: int = 8000,
    rules_path: str = "data/drug_contraindication_rules.json",
    db_path: str = "data/history.db",
    reload: bool = False
):
    """运行 API 服务器"""
    if not FASTAPI_AVAILABLE:
        raise ImportError("FastAPI 未安装。请运行: pip install fastapi uvicorn")

    app = create_app(rules_path, db_path)

    logger.info(f"启动 API 服务器: http://{host}:{port}")
    logger.info(f"Swagger UI: http://{host}:{port}/docs")

    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )


# CLI 入口
def main():
    """CLI 入口"""
    import argparse

    parser = argparse.ArgumentParser(description="药房互斥知识图谱检测引擎 API 服务")
    parser.add_argument("--host", default="0.0.0.0", help="服务地址")
    parser.add_argument("--port", type=int, default=8000, help="服务端口")
    parser.add_argument("--rules", default="data/drug_contraindication_rules.json", help="规则文件路径")
    parser.add_argument("--db", default="data/history.db", help="历史数据库路径")
    parser.add_argument("--reload", action="store_true", help="启用热重载")

    args = parser.parse_args()

    run_server(
        host=args.host,
        port=args.port,
        rules_path=args.rules,
        db_path=args.db,
        reload=args.reload
    )


if __name__ == "__main__":
    main()