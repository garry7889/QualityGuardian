/// <reference types="vite/client" />

declare module '*.md?raw' {
  const source: string
  export default source
}

interface ImportMetaEnv {
  readonly VITE_DATA_SOURCE?: 'sample' | 'http'
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
