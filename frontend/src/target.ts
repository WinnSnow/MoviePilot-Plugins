/// <reference types="vite/client" />
import { version as v2Version } from '../package.json'
import { WeComIPGuard } from '../../package.v3.json'

export const v3 = import.meta.env.MODE === 'v3'
export const version = v3 ? WeComIPGuard.version : v2Version
