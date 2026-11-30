import { useEffect, useState } from 'react';
import { ReloadOutlined } from '@ant-design/icons';
import { Alert, Button, Card, Descriptions, Drawer, Empty, Input, Select, Space, Spin, Table, Tabs, Tag } from 'antd';
import type { TableColumnsType } from 'antd';
import dayjs from 'dayjs';
import { Link, useOutletContext, useSearchParams } from 'react-router-dom';
import type { MainLayoutOutletContext } from '../../layouts/MainLayout';
import { buildNodeDetailPath, consolePath } from '../../routes/config';
import { useWorkloads, WORKLOADS_ENDPOINT } from './workloadService';
import type { Workload, WorkloadPage, WorkloadState } from './workloadService';
import './WorkloadsPage.css';

const states: Record<WorkloadState, [string, string]> = {
  submitting: ['正在提交 Job', 'processing'],
  pending: ['等待 Pod', 'processing'],
  image_preparing: ['镜像准备中', 'processing'],
  image_error: ['镜像准备失败', 'error'],
  starting: ['容器准备中', 'processing'],
  assigned: ['分片已分配', 'processing'],
  running: ['执行中', 'success'],
  idle: ['就绪，等待分片', 'cyan'],
  failed: ['执行异常', 'error'],
  reclaiming: ['回收中', 'warning'],
  reclaimed: ['已回收', 'default'],
  unknown: ['状态待核对', 'warning'],
};

const taskStates: Record<string, string> = {
  PENDING: '待执行', QUEUED: '待执行', RUNNING: '运行中', SUCCEEDED: '已完成',
  FAILED: '失败', CANCELED: '已取消', TIMED_OUT: '已超时',
};
const podStates: Record<string, string> = {
  Pending: '等待中', Running: '运行中', Succeeded: '已完成', Failed: '失败', Unknown: '未知',
};
const time = (value?: string | null) => value ? dayjs(value).format('YYYY-MM-DD HH:mm:ss') : '—';

function StateTag({ state }: { state: WorkloadState }) {
  const [label, color] = states[state];
  return <Tag color={color}>{label}</Tag>;
}

function WorkloadDrawer({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { data: item, error, loading, refresh } = useWorkloads<Workload>(
    id ? `${WORKLOADS_ENDPOINT}/${encodeURIComponent(id)}` : null,
  );
  const unitLabel = item?.kind === 'session' || item?.segment_kind === 'video_segment' ? '分片' : '工作单元';
  return (
    <Drawer title="工作负载详情" open={id !== null} onClose={onClose} width={680} className="workload-drawer">
      {error && <Alert type="warning" showIcon message={error} action={<Button onClick={refresh}>重试</Button>} />}
      {loading && <Spin />}
      {item && (
        <Space direction="vertical" size={18} className="workload-drawer__content">
          <Space wrap>
            <StateTag state={item.state} />
            <Link to={consolePath('detail', item.task_id)}>{item.task_name} · 查看任务详情</Link>
          </Space>
          {item.state === 'unknown' && (
            <Alert type="warning" showIcon message="当前状态待核对，以下 Pod 数据为最近一次可用观测。" />
          )}
          <Descriptions bordered size="small" column={2} title="任务与执行">
            <Descriptions.Item label="任务状态">{taskStates[item.task_status] ?? item.task_status}</Descriptions.Item>
            <Descriptions.Item label="执行方式">{item.kind === 'session' ? '节点会话复用' : '独立任务 Job'}</Descriptions.Item>
            <Descriptions.Item label="目标节点">
              {item.physical_node_id
                ? <Link to={buildNodeDetailPath(item.physical_node_id)}>{item.node_name}</Link>
                : item.node_name}
            </Descriptions.Item>
            <Descriptions.Item label="实际 K3s 节点">{item.actual_kube_node ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="管理集群 ID">{item.pool_cluster_id ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="K3s 集群 / 命名空间">
              {item.k3s_cluster ?? '—'} / {item.namespace ?? '—'}
            </Descriptions.Item>
            <Descriptions.Item label={item.kind === 'session' ? `当前${unitLabel}` : unitLabel}>
              {item.segment_number ?? '—'}
            </Descriptions.Item>
            <Descriptions.Item label={`已完成${unitLabel}`}>{item.completed}</Descriptions.Item>
            <Descriptions.Item label="执行尝试" span={2}>
              {item.attempt_id ?? '—'}
              {item.attempt_status && ` · ${taskStates[item.attempt_status] ?? item.attempt_status}`}
            </Descriptions.Item>
            <Descriptions.Item label="资源请求" span={2}>
              CPU {item.cpu_cores ?? '—'} 核　内存 {item.memory_mb ?? '—'} MiB　GPU {
                item.gpu_access === null ? '—' : item.gpu_access ? '已申请' : '未申请'
              }
            </Descriptions.Item>
            <Descriptions.Item label="创建时间">{time(item.created_at)}</Descriptions.Item>
            <Descriptions.Item label="最近心跳">{time(item.heartbeat_at)}</Descriptions.Item>
            <Descriptions.Item label="最近 K3s 查询">{time(item.observed_at)}</Descriptions.Item>
            <Descriptions.Item label="最后见到 Pod">{time(item.last_pod_at)}</Descriptions.Item>
            {item.finished_at && <Descriptions.Item label="结束时间" span={2}>{time(item.finished_at)}</Descriptions.Item>}
          </Descriptions>
          <Descriptions bordered size="small" column={1} title="Job、Pod 与镜像">
            <Descriptions.Item label="Job">{item.job_name ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="Job UID">{item.job_uid ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="配置镜像">{item.image ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="Pod">{item.pod_name ?? '—'}</Descriptions.Item>
            <Descriptions.Item label="Pod UID">{item.pod_uid ?? '—'}</Descriptions.Item>
          </Descriptions>
          {item.pods.map(pod => (
            <Descriptions key={pod.uid} bordered size="small" column={1}
              title={`${item.pod_snapshot === 'last' ? '最后一次' : '当前'} Pod 观测 · ${pod.name}`}>
              <Descriptions.Item label="Pod 状态">{podStates[pod.phase] ?? pod.phase}</Descriptions.Item>
              <Descriptions.Item label="容器">{pod.container_name ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="实际镜像 ID">{pod.image_id ?? '—'}</Descriptions.Item>
              <Descriptions.Item label="容器 ID">{pod.container_id ?? '—'}</Descriptions.Item>
              {Boolean(pod.reasons?.length) && <Descriptions.Item label="状态原因">{pod.reasons?.join('、')}</Descriptions.Item>}
            </Descriptions>
          ))}
          {item.error && <Alert type="warning" showIcon message={item.error} />}
        </Space>
      )}
    </Drawer>
  );
}

const pageSize = 15;
const views = ['active', 'history', 'all'] as const;
type View = typeof views[number];

export function WorkloadsPage() {
  const [search, setSearch] = useSearchParams();
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const { setHeaderUpdatedAt } = useOutletContext<MainLayoutOutletContext>();
  const viewParam = search.get('view');
  const view = views.includes(viewParam as View) ? viewParam as View : 'active';
  const nodeId = search.get('node') ?? '';
  const taskId = search.get('task') ?? '';
  const keyword = search.get('q') ?? '';
  const status = search.get('state') ?? '';
  const params = new URLSearchParams({ view, page: String(page), page_size: String(pageSize) });
  if (nodeId) params.set('node_id', nodeId);
  if (taskId) params.set('task_id', taskId);
  if (keyword) params.set('q', keyword);
  if (Object.prototype.hasOwnProperty.call(states, status)) params.set('state', status);
  const { data, error, loading, refresh } = useWorkloads<WorkloadPage>(`${WORKLOADS_ENDPOINT}?${params}`);
  useEffect(() => {
    if (data) setHeaderUpdatedAt(data.updated_at);
  }, [data, setHeaderUpdatedAt]);

  function updateFilter(field: string, value: string) {
    const next = new URLSearchParams(search);
    if (value) next.set(field, value);
    else next.delete(field);
    setPage(1);
    setSearch(next, { replace: true });
  }

  const columns: TableColumnsType<Workload> = [
    { title: '节点', width: 140, render: (_, row) => (
      <div className="workload-cell"><strong>{row.node_name}</strong><small>{row.actual_kube_node ?? row.node_id}</small></div>
    ) },
    { title: '关联任务', width: 195, render: (_, row) => (
      <div className="workload-cell">
        <Link to={consolePath('detail', row.task_id)}>{row.task_name}</Link>
        <small>{row.kind === 'session' ? '会话复用' : '独立 Job'} · 已完成 {row.completed}</small>
      </div>
    ) },
    { title: 'Pod / Job', width: 250, render: (_, row) => (
      <div className="workload-cell">
        <Button type="link" onClick={() => setSelected(row.id)}>{row.pod_name ?? row.job_name ?? row.id}</Button>
        {row.pod_name && <small>{row.job_name}</small>}
      </div>
    ) },
    { title: '工作负载状态', width: 145, render: (_, row) => <StateTag state={row.state} /> },
    { title: '镜像', width: 265, render: (_, row) => <span className="workload-cell__image">{row.image ?? '—'}</span> },
    { title: '最近观测', width: 170, render: (_, row) => time(row.observed_at) },
    { title: '操作', width: 90, render: (_, row) => <Button type="link" onClick={() => setSelected(row.id)}>查看详情</Button> },
  ];

  return (
    <main className="workloads-page" aria-labelledby="workloads-heading">
      <header className="workloads-page__heading">
        <div>
          <h1 id="workloads-heading">工作负载与镜像</h1>
          <p>查看平台任务在各节点部署的容器与镜像</p>
        </div>
        <Space wrap>
          {data && !error && <span className="workloads-page__time">更新时间 {dayjs(data.updated_at).format('HH:mm:ss')}</span>}
          <Button icon={<ReloadOutlined />} onClick={refresh}>刷新</Button>
        </Space>
      </header>
      <Card className="workloads-page__panel">
        <Tabs activeKey={view} items={[
          { key: 'active', label: '当前工作负载' },
          { key: 'history', label: '已回收' },
          { key: 'all', label: '全部记录' },
        ]} onChange={key => updateFilter('view', key === 'active' ? '' : key)} />
        <div className="workloads-page__filters">
          <Select aria-label="筛选执行节点" placeholder="全部节点" allowClear value={nodeId || undefined}
            options={data?.nodes.map(node => ({ value: node.id, label: node.name }))}
            onChange={value => updateFilter('node', value ?? '')} />
          <Select aria-label="筛选工作负载状态" placeholder="全部状态" allowClear value={status || undefined}
            options={Object.entries(states).map(([value, [label]]) => ({ value, label }))}
            onChange={value => updateFilter('state', value ?? '')} />
          <Input.Search key={keyword} defaultValue={keyword} maxLength={200} allowClear
            aria-label="搜索工作负载" placeholder="搜索任务、Pod、Job 或镜像"
            onSearch={value => updateFilter('q', value.trim())} />
          {taskId && <Tag closable onClose={() => updateFilter('task', '')}>任务 {taskId}</Tag>}
        </div>
        {error && <Alert type="warning" showIcon message={error} description={data ? '保留上次查询结果。' : undefined} />}
        <Table<Workload> rowKey="id" columns={columns} dataSource={data?.items ?? []} loading={loading}
          scroll={{ x: 1255 }}
          locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={
            error ? '查询失败' : view === 'active' && !keyword && !nodeId && !taskId && !status ? '当前没有任务工作负载' : '没有匹配的工作负载'
          } /> }}
          pagination={{
            current: data?.page ?? page, pageSize, total: data?.total ?? 0, showSizeChanger: false,
            showTotal: total => `共 ${total} 条`, onChange: setPage,
          }} />
      </Card>
      <WorkloadDrawer id={selected} onClose={() => setSelected(null)} />
    </main>
  );
}
