// Friendly names for the wire types generated from the backend's OpenAPI (src/gen/api.ts).
// Discriminator fields have defaults in pydantic, so the generator marks them optional;
// the server always sends them, so these aliases make them required for narrowing.
import type { components } from './gen/api'

type S = components['schemas']
type Tag<T, K extends keyof T> = T & Required<Pick<T, K>>

export type Workflow = S['Workflow']
export type NodeDoc = S['NodeDoc']
export type EdgeDoc = S['EdgeDoc']
export type Position = S['Position']

export type AddNode = Tag<S['AddNode'], 'op'>
export type InsertNode = Tag<S['InsertNode'], 'op'>
export type SetParams = Tag<S['SetParams'], 'op'>
export type SetLabel = Tag<S['SetLabel'], 'op'>
export type MoveNodes = Tag<S['MoveNodes'], 'op'>
export type Connect = Tag<S['Connect'], 'op'>
export type Disconnect = Tag<S['Disconnect'], 'op'>
export type RemoveNodes = Tag<S['RemoveNodes'], 'op'>
export type LoadWorkflow = Tag<S['LoadWorkflow'], 'op'>
export type Command = AddNode | InsertNode | SetParams | SetLabel | MoveNodes | Connect | Disconnect | RemoveNodes | LoadWorkflow

export type CatalogManifest = S['CatalogManifest']
export type TransformerSpec = S['TransformerSpec']
export type ParamSpec = S['ParamSpec']
export type ParamWidget = ParamSpec['widget']
export type InPortSpec = S['InPortSpec']
export type OutPortSpec = S['OutPortSpec']

export type CompileResult = S['CompileResult']
export type Diagnostic = S['Diagnostic']
export type PortColumn = S['PortColumn']

export type PreviewResult = Tag<S['PreviewResult'], 'kind'>
export type CountResult = Tag<S['CountResult'], 'kind'>
export type DescribeResult = Tag<S['DescribeResult'], 'kind'>
export type WriteResult = Tag<S['WriteResult'], 'kind'>
export type ExecResult = PreviewResult | CountResult | DescribeResult | WriteResult
export type ExecError = S['ExecError']
export type Done = Tag<S['Done'], 'state'> & { result: ExecResult }
export type Pending = Tag<S['Pending'], 'state'>
export type Failed = Tag<S['Failed'], 'state'>
export type Ticket = Done | Pending | Failed

export type PreviewTarget = Tag<S['PreviewTarget'], 'kind'>
export type CountTarget = Tag<S['CountTarget'], 'kind'>
export type DescribeTarget = Tag<S['DescribeTarget'], 'kind'>
export type WriteTarget = Tag<S['WriteTarget'], 'kind'>
export type Target = PreviewTarget | CountTarget | DescribeTarget | WriteTarget

export type Me = S['Me']
export type TableHit = S['TableHit']
export type TableDetail = S['TableDetail']
export type SavedRevision = S['SavedRevision']
export type LoadedWorkflow = S['LoadedWorkflow']

export type PortKey = `${string}.${string}`
export const portKey = (node: string, port: string): PortKey => `${node}.${port}` as PortKey
export function parsePortKey(key: string): { node: string; port: string } {
  const i = key.indexOf('.')
  return { node: key.slice(0, i), port: key.slice(i + 1) }
}
