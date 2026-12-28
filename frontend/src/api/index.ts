import { sampleQualityApi } from './sampleData'
import { createHttpQualityApi } from './httpApi'
import type { QualityApi } from './types'

export type DataSourceMode = 'sample' | 'http'

export const dataSourceMode: DataSourceMode =
  import.meta.env.VITE_DATA_SOURCE === 'http' ? 'http' : 'sample'

export const dataSourceLabel = dataSourceMode === 'http' ? 'HTTP API（拟议接口）' : '离线样例'

export const qualityApi: QualityApi =
  dataSourceMode === 'http'
    ? createHttpQualityApi(import.meta.env.VITE_API_BASE_URL ?? '')
    : sampleQualityApi
