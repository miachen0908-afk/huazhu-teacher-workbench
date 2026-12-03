# 离线图片识别资源

- 浏览器和 Worker 脚本来自 [Tesseract.js 7.0.0](https://www.npmjs.com/package/tesseract.js/v/7.0.0)。
- 内嵌 WebAssembly 的 LSTM 引擎来自 [tesseract.js-core 7.0.0](https://www.npmjs.com/package/tesseract.js-core/v/7.0.0)。
- 简体中文语言模型来自 [@tesseract.js-data/chi_sim 1.0.0](https://www.npmjs.com/package/@tesseract.js-data/chi_sim/v/1.0.0) 的 `4.0.0_best_int` 目录。模型的 [Apache 2.0 许可](https://github.com/tesseract-ocr/tessdata_best/blob/main/LICENSE) 和引擎相同，许可文本见本目录。

浏览器从工作台运行地址加载这些文件。保留脚本、三种 LSTM 引擎和简体中文语言模型即可离线识别。
