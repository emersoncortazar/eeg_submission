// Runs the browser model beside the page, not in it. A browser slows a page whose tab is behind another; it does not slow this.
import { WebWorkerMLCEngineHandler } from '@mlc-ai/web-llm'

const handler = new WebWorkerMLCEngineHandler()
self.onmessage = (e: MessageEvent) => handler.onmessage(e)
