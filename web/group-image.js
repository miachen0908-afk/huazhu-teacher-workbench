let tesseractLoading;

function loadTesseract(){
  if(!tesseractLoading){
    tesseractLoading=new Promise((resolve,reject)=>{
      const script=document.createElement('script');
      script.src='/ocr/tesseract.min.js';
      script.onload=()=>resolve(window.Tesseract);
      script.onerror=()=>reject(new Error('本地图片识别组件不可用，请检查工作台文件是否完整。'));
      document.head.append(script);
    }).catch(error=>{
      tesseractLoading=null;
      throw error;
    });
  }
  return tesseractLoading;
}

export async function recognizeGroupImage(file, progress, signal){
  const engine=await loadTesseract();
  signal.throwIfAborted();
  let worker, rejectFailure;
  const failed=new Promise((_,reject)=>{rejectFailure=reject;});
  const abort=()=>rejectFailure(signal.reason);
  signal.addEventListener('abort',abort,{once:true});
  const started=engine.createWorker('chi_sim',engine.OEM.LSTM_ONLY,{
    workerPath:'/ocr/worker.min.js',corePath:'/ocr',langPath:'/ocr',workerBlobURL:false,cacheMethod:'none',
    logger:entry=>progress(entry.status==='recognizing text'?Math.round(entry.progress*100):null),
    errorHandler:()=>rejectFailure(new Error('无法完成本地图片识别。请重新选择图片，或使用表格与文本导入。')),
  }).then(current=>{
    worker=current;
    if(signal.aborted) worker.terminate();
    return current;
  });
  try{
    await Promise.race([started,failed]);
    await Promise.race([worker.setParameters({tessedit_pageseg_mode:engine.PSM.AUTO}),failed]);
    signal.throwIfAborted();
    const {data}=await Promise.race([worker.recognize(file),failed]);
    return data.text;
  }finally{
    signal.removeEventListener('abort',abort);
    if(worker) await worker.terminate();
  }
}
