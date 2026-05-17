"""增量检测模块 - 支持增量加载新医嘱和Webhook回调通知"""

import json
import time
import threading
from typing import Dict, List, Optional, Any, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from queue import Queue
import requests


@dataclass
class WebhookConfig:
    """Webhook配置"""
    url: str
    event_type: str
    enabled: bool = True
    retry_count: int = 3
    timeout: int = 10


@dataclass
class ConflictEvent:
    """冲突事件"""
    event_id: str
    timestamp: str
    conflict: Dict[str, Any]
    event_type: str = "new_conflict"


class IncrementalDetector:
    """增量检测器"""

    def __init__(self, base_detector):
        self.base_detector = base_detector
        self._last_check_time: Optional[str] = None
        self._new_conflicts: List[Dict[str, Any]] = []
        self._webhooks: Dict[str, WebhookConfig] = {}
        self._webhook_queue: Queue = Queue()
        self._webhook_thread: Optional[threading.Thread] = None
        self._running = False

    def load_new_orders(self, since_timestamp: str, orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """加载自指定时间戳以来的新医嘱"""
        self._last_check_time = since_timestamp

        new_orders = []
        for order in orders:
            order_time = order.get('order_time', '')
            if order_time and order_time > since_timestamp:
                new_orders.append(order)

        return new_orders

    def check_incremental(self, new_orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """增量检测新医嘱的冲突"""
        if not new_orders:
            return []

        self._new_conflicts = []
        for order in new_orders:
            conflicts = self.base_detector.detect_order_conflicts(order)
            self._new_conflicts.extend(conflicts)

        # 触发webhook
        for conflict in self._new_conflicts:
            self._trigger_webhooks(conflict)

        return self._new_conflicts

    def get_new_conflicts_since(self, last_check_time: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取自上次检查以来的新冲突"""
        since = last_check_time or self._last_check_time
        if not since:
            return self._new_conflicts

        return [c for c in self._new_conflicts if c.get('order_time', '') > since]

    def register_webhook(self, url: str, event_type: str = "new_conflict") -> bool:
        """注册Webhook回调"""
        try:
            webhook = WebhookConfig(url=url, event_type=event_type)
            self._webhooks[url] = webhook

            # 启动webhook处理线程
            if not self._running:
                self._start_webhook_processor()

            return True
        except Exception:
            return False

    def unregister_webhook(self, url: str) -> bool:
        """取消注册Webhook"""
        if url in self._webhooks:
            del self._webhooks[url]
            return True
        return False

    def _start_webhook_processor(self) -> None:
        """启动Webhook处理线程"""
        self._running = True
        self._webhook_thread = threading.Thread(target=self._webhook_processor, daemon=True)
        self._webhook_thread.start()

    def _webhook_processor(self) -> None:
        """Webhook处理循环"""
        while self._running:
            try:
                event = self._webhook_queue.get(timeout=1)
                self._send_webhook(event)
            except Exception:
                continue

    def _trigger_webhooks(self, conflict: Dict[str, Any]) -> None:
        """触发所有注册的Webhooks"""
        event = ConflictEvent(
            event_id=f"evt_{int(time.time() * 1000)}",
            timestamp=datetime.now().isoformat(),
            conflict=conflict,
            event_type="new_conflict"
        )

        for url, webhook in self._webhooks.items():
            if webhook.enabled:
                self._webhook_queue.put((webhook, event))

    def _send_webhook(self, payload: tuple) -> None:
        """发送Webhook请求"""
        webhook, event = payload

        for attempt in range(webhook.retry_count):
            try:
                response = requests.post(
                    webhook.url,
                    json={
                        'event_id': event.event_id,
                        'timestamp': event.timestamp,
                        'event_type': event.event_type,
                        'data': event.conflict
                    },
                    timeout=webhook.timeout
                )
                if response.status_code == 200:
                    break
            except Exception:
                if attempt < webhook.retry_count - 1:
                    time.sleep(1)  # 重试前等待

    def trigger_webhook(self, conflict: Dict[str, Any]) -> None:
        """手动触发Webhook"""
        self._trigger_webhooks(conflict)

    def get_new_conflicts_count(self) -> int:
        """获取新增冲突数量"""
        return len(self._new_conflicts)

    def clear_new_conflicts(self) -> None:
        """清除新冲突记录"""
        self._new_conflicts.clear()

    def get_last_check_time(self) -> Optional[str]:
        """获取上次检查时间"""
        return self._last_check_time

    def stop(self) -> None:
        """停止增量检测器"""
        self._running = False
        if self._webhook_thread:
            self._webhook_thread.join(timeout=5)

    def get_webhook_status(self) -> List[Dict[str, Any]]:
        """获取Webhook注册状态"""
        return [
            {
                'url': url,
                'event_type': wh.event_type,
                'enabled': wh.enabled
            }
            for url, wh in self._webhooks.items()
        ]

    def enable_webhook(self, url: str) -> bool:
        """启用Webhook"""
        if url in self._webhooks:
            self._webhooks[url].enabled = True
            return True
        return False

    def disable_webhook(self, url: str) -> bool:
        """禁用Webhook"""
        if url in self._webhooks:
            self._webhooks[url].enabled = False
            return True
        return False

    def export_events(self, output_path: str) -> bool:
        """导出自上次检查以来的冲突事件到JSON文件"""
        try:
            events = [
                {
                    'event_id': f"evt_{i}_{int(time.time() * 1000)}",
                    'timestamp': datetime.now().isoformat(),
                    'conflict': conflict
                }
                for i, conflict in enumerate(self._new_conflicts)
            ]

            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'last_check_time': self._last_check_time,
                    'total_events': len(events),
                    'events': events
                }, f, ensure_ascii=False, indent=2)

            return True
        except Exception:
            return False


class IncrementalDetectorWithCallback:
    """支持回调函数的增量检测器"""

    def __init__(self, base_detector):
        self.base_detector = base_detector
        self._callbacks: List[Callable] = []
        self._last_check_time: Optional[str] = None
        self._new_conflicts: List[Dict[str, Any]] = []

    def add_callback(self, callback: Callable[[List[Dict[str, Any]]], None]) -> None:
        """添加冲突检测回调函数"""
        self._callbacks.append(callback)

    def remove_callback(self, callback: Callable) -> bool:
        """移除回调函数"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
            return True
        return False

    def load_new_orders(self, since_timestamp: str, orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """加载自指定时间戳以来的新医嘱"""
        self._last_check_time = since_timestamp

        new_orders = []
        for order in orders:
            order_time = order.get('order_time', '')
            if order_time and order_time > since_timestamp:
                new_orders.append(order)

        return new_orders

    def check_incremental(self, new_orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """增量检测并触发回调"""
        if not new_orders:
            return []

        self._new_conflicts = []
        for order in new_orders:
            conflicts = self.base_detector.detect_order_conflicts(order)
            self._new_conflicts.extend(conflicts)

        # 触发回调
        for callback in self._callbacks:
            try:
                callback(self._new_conflicts)
            except Exception:
                continue

        return self._new_conflicts

    def get_new_conflicts_since(self, last_check_time: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取自上次检查以来的新冲突"""
        since = last_check_time or self._last_check_time
        if not since:
            return self._new_conflicts

        return [c for c in self._new_conflicts if c.get('order_time', '') > since]

    def get_new_conflicts_count(self) -> int:
        """获取新增冲突数量"""
        return len(self._new_conflicts)

    def clear_new_conflicts(self) -> None:
        """清除新冲突记录"""
        self._new_conflicts.clear()

    def get_last_check_time(self) -> Optional[str]:
        """获取上次检查时间"""
        return self._last_check_time