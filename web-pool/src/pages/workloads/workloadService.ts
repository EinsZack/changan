import { useEffect, useState } from 'react';
import { apiClient } from '../../services/apiClient';

export const WORKLOADS_ENDPOINT = '/api/v1/workloads';

export type WorkloadState = 'submitting' | 'pending' | 'image_preparing' | 'image_error'
  | 'starting' | 'assigned' | 'running' | 'idle' | 'failed' | 'reclaiming' | 'reclaimed' | 'unknown';

export interface Pod {
  uid: string;
  name: string;
  node_name: string | null;
  phase: string;
  reasons?: string[];
  image_id?: string | null;
  container_id?: string | null;
  container_name?: string | null;
}

export interface Workload {
  id: string;
  kind: 'session' | 'job';
  state: WorkloadState;
  task_id: string;
  task_name: string;
  task_status: string;
  node_id: string;
  node_name: string;
  physical_node_id: string | null;
  pool_cluster_id: string | null;
  k3s_cluster: string | null;
  namespace: string | null;
  actual_node: string | null;
  target_kube_node: string | null;
  actual_kube_node: string | null;
  job_name: string | null;
  job_uid: string | null;
  pod_name: string | null;
  pod_uid: string | null;
  pods: Pod[];
  pod_snapshot: 'current' | 'last';
  image: string | null;
  cpu_cores: number | null;
  memory_mb: number | null;
  gpu_access: boolean | null;
  attempt_id: string | null;
  attempt_status: string | null;
  segment_number: number | null;
  segment_kind: string | null;
  completed: number;
  model_load_count: number | null;
  created_at: string;
  updated_at: string;
  observed_at: string | null;
  last_pod_at: string | null;
  finished_at: string | null;
  heartbeat_at: string | null;
  error: string | null;
}

export interface WorkloadPage {
  items: Workload[];
  total: number;
  page: number;
  page_size: number;
  updated_at: string;
  nodes: { id: string; name: string }[];
}

const POLL_MS = 4_000;

export function useWorkloads<T>(url: string | null) {
  const [response, setResponse] = useState<{ url: string; data?: T; error?: string }>();
  const [refreshToken, setRefreshToken] = useState(0);

  useEffect(() => {
    if (!url) return;
    const endpoint = url;
    const controller = new AbortController();
    let timer: number | undefined;
    async function load() {
      try {
        const { data } = await apiClient.get<T>(endpoint, { signal: controller.signal });
        if (!controller.signal.aborted) setResponse({ url: endpoint, data });
      } catch {
        if (!controller.signal.aborted) {
          setResponse(previous => ({
            url: endpoint, data: previous?.url === endpoint ? previous.data : undefined,
            error: '暂时无法查询工作负载，请检查平台连接后重试。',
          }));
        }
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(load, POLL_MS);
      }
    }
    void load();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [url, refreshToken]);

  const current = response?.url === url ? response : undefined;
  return { ...current, loading: Boolean(url && !current), refresh: () => setRefreshToken(value => value + 1) };
}
