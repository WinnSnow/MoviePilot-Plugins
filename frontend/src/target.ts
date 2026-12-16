/// <reference types="vite/client" />
import { version as v2Version } from '../package.json'
import { WeComIPGuard } from '../../package.v3.json'

export const v3 = import.meta.env.MODE === 'v3'
export const version = v3 ? WeComIPGuard.version : v2Version
export const codeCommand = v3 ? '「/验证码 6位验证码」或「/wxcode 6位验证码」' : '「/wxcode 6位验证码」'
export const statusCommand = v3 ? '/状态 或 /wxstatus' : '/wxstatus'
