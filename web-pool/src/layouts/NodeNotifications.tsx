import { useEffect } from 'react';
import { Button, notification as antdNotification } from 'antd';
import { useNavigate } from 'react-router-dom';
import { buildNodeDetailPath, buildPendingNodesPath, ROUTES } from '../routes/config';
import { getNodeDataMode, getNodes, getPendingNodes } from '../services/nodeService';
import type { NodeSummary } from '../types/node';

const POLL_INTERVAL_MS = 8_000;
const pendingKey = 'node-alert-pending';
const statusAlerts = [
  { status: 'offline', key: 'node-alert-offline', title: '节点离线', type: 'warning' },
  { status: 'abnormal', key: 'node-alert-abnormal', title: '节点异常', type: 'error' },
] as const;

function describeNodes(nodes: NodeSummary[]) {
  const names = nodes.slice(0, 3).map((node) => node.name).join('、');
  return nodes.length > 3 ? `${names} 等 ${nodes.length} 个节点` : names;
}

export function NodeNotifications() {
  const [notification, contextHolder] = antdNotification.useNotification({ placement: 'topRight', top: 80 });
  const navigate = useNavigate();

  useEffect(() => {
    if (getNodeDataMode() === 'mock') return;

    const controller = new AbortController();
    let timer: number | undefined;
    let pendingIds = new Set<string>();
    let previousStatuses: Map<string, NodeSummary['operationalStatus']> | undefined;
    let pendingNoticeVisible = false;

    function show(
      key: string, title: string, description: string, action: string, path: string,
      type: 'info' | 'warning' | 'error', duration: number, onClose?: () => void,
    ) {
      function openPage() {
        notification.destroy(key);
        onClose?.();
        navigate(path, { state: { refreshNodes: true } });
      }

      notification.open({
        key,
        type,
        message: title,
        description,
        role: type === 'error' ? 'alert' : 'status',
        duration,
        pauseOnHover: true,
        onClick: openPage,
        onClose,
        style: { cursor: 'pointer' },
        actions: (
          <Button type="primary" size="small" onClick={(event) => {
            event.stopPropagation();
            openPage();
          }}>
            {action}
          </Button>
        ),
      });
    }

    function updatePending(nodes: NodeSummary[]) {
      const hasNewRequest = nodes.some((node) => !pendingIds.has(node.id));
      const countChanged = pendingIds.size !== nodes.length;
      pendingIds = new Set(nodes.map((node) => node.id));
      if (!nodes.length) {
        if (pendingNoticeVisible) notification.destroy(pendingKey);
        pendingNoticeVisible = false;
        return;
      }
      if (hasNewRequest || (pendingNoticeVisible && countChanged)) {
        pendingNoticeVisible = true;
        show(pendingKey, '新节点接入申请', `${describeNodes(nodes)}等待审批。`,
          '前往审批', buildPendingNodesPath(), 'info', 0,
          () => { pendingNoticeVisible = false; });
      }
    }

    function updateStatuses(nodes: NodeSummary[]) {
      const monitored = nodes.filter((node) => node.nodeSource === 'agent'
        && node.poolMembership === 'in_pool' && node.registrationStatus === 'registered');
      const previous = previousStatuses;
      previousStatuses = new Map(monitored.map((node) => [node.id, node.operationalStatus]));
      if (!previous) return;

      for (const { status, key, title, type } of statusAlerts) {
        const changed = monitored.filter((node) => node.operationalStatus === status
          && previous.has(node.id) && previous.get(node.id) !== status);
        if (!changed.length) continue;

        const single = changed.length === 1;
        show(key, title, `${describeNodes(changed)}${status === 'offline' ? '已离线' : '状态异常'}。`,
          single ? '查看节点详情' : '查看节点列表',
          single ? buildNodeDetailPath(changed[0].id) : `${ROUTES.nodes}?status=${status}`,
          type, 12);
      }
    }

    async function poll() {
      const [pending, nodes] = await Promise.allSettled([
        getPendingNodes(controller.signal),
        getNodes({}, controller.signal),
      ]);
      if (controller.signal.aborted) return;
      if (pending.status === 'fulfilled') updatePending(pending.value.items);
      if (nodes.status === 'fulfilled') updateStatuses(nodes.value.items);
      timer = window.setTimeout(poll, POLL_INTERVAL_MS);
    }

    void poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      notification.destroy(pendingKey);
      for (const { key } of statusAlerts) notification.destroy(key);
    };
  }, [navigate, notification]);

  return contextHolder;
}
