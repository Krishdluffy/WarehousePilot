import { defineConfig } from "vite"
import tailwind from "@tailwindcss/vite"
import { viteSingleFile } from "vite-plugin-singlefile"
export default defineConfig({
 plugins:[tailwind(),viteSingleFile()],
 server:{proxy:{"/api":"http://127.0.0.1:8020","/docs":"http://127.0.0.1:8020","/openapi.json":"http://127.0.0.1:8020"}}
})
