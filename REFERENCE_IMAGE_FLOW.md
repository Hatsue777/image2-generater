# 图生图（带参考图）完整代码流程分析

## 目录
1. 参考图处理流程
2. FormData 构建详解
3. fetch 调用参数
4. 响应处理流程
5. node.dataUri 存储机制
6. 关键行号速查表

---

## 1. 参考图处理流程

### 变量定义 (行 375-386)
- referenceImageBase64 = null (行375)
- referenceImageName = null (行376)
- memoryImageStore = {} (行386)

### 路径 A: 文件上传 (行636-649)
handleRefUpload (行636) → processRefFile (行641)

processRefFile 核心逻辑:
  reader.onload = (e) => {
    referenceImageBase64 = e.target.result  // 关键赋值！data URI格式
  }
  reader.readAsDataURL(file)  // 返回: data:image/png;base64,...

### 路径 B: 拖放上传 (行410-417)
drop事件 → processRefFile(file)  // 复用同一处理函数

### 路径 C: 使用已有图片
useAsReference (行665): referenceImageBase64 = currentPreviewData
useAsReferenceFor (行673):
  1) 优先从 memoryImageStore[nodeId] 读取
  2) fallback 从 chain.nodes[nodeId].dataUri 读取

### 清除参考图 (行696-704)
clearReference: referenceImageBase64 = null

### hasRef 判断 (行878)
const hasRef = !!referenceImageBase64  // 决定 edits vs generations

---

## 2. FormData 构建详解 (行882-897)

图生图分支:

if (hasRef) {
  const formData = new FormData();

  // Step1: base64 -> Blob (双重fetch: dataURI -> Response -> Blob)
  const refBlob = await (await fetch(referenceImageBase64)).blob();
  const ext = outputFormat === 'jpeg' ? 'jpg' : outputFormat;
  formData.append('image', refBlob, 'image.' + ext);

  // Step2: 文本参数
  formData.append('prompt', prompt);
  formData.append('model', MODEL);      // 'gpt-image-2'
  formData.append('n', String(n));      // 1-4
  formData.append('size', size);        // '1024x1024'
  formData.append('quality', quality);  // 'high'|'medium'|'low'|'auto'

  // Step3: 条件字段
  if (shouldSendResponseFormat())
    formData.append('response_format', 'b64_json');

  // Step4: 动态字段名 (不同API提供商)
  formData.append(formatFieldName, outputFormat);
  // formatFieldName: 'output_format' (dmxapi) 或 'format' (yunwu-ai)

  formData.append('moderation', 'low');  // 固定 'low'
}

文生图分支 (行906-915):
  const payload = {
    model: MODEL, prompt, n, size, quality,
    moderation: 'low'
  };
  if (shouldSendResponseFormat()) payload.response_format = 'b64_json';
  payload[formatFieldName] = outputFormat;

---

## 3. fetch 调用参数

图生图 - 行899-903:
  URL: getApiBase() + /images/edits
  Method: POST
  Headers: { Authorization: Bearer <apiKey> }  // 仅此一个
  Body: formData  // FormData自动设置 multipart/form-data

文生图 - 行917-924:
  URL: getApiBase() + /images/generations
  Method: POST
  Headers: {
    Authorization: Bearer <apiKey>,
    Content-Type: application/json
  }
  Body: JSON.stringify(payload)

---

## 4. 响应处理流程 (行935-1032)

1. 响应解析 (行935):
   const data = await response.json();

2. 链初始化 (行938-950):
   const chainId = currentChainId || 'chain_' + Date.now() + '_' + random;
   store.chains[chainId] = { id, name, nodes: {}, createdAt, updatedAt };

3. 遍历 data.data 创建节点 (行957-995):
   data.data.forEach((item, i) => {
     // nodeId 生成
     const nodeId = 'node_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2,8);

     // dataUri 构建 (核心!)
     if (item.b64_json) {
       const mime = outputFormat === 'jpeg' ? 'image/jpeg'
                    : outputFormat === 'webp' ? 'image/webp' : 'image/png';
       dataUri = 'data:' + mime + ';base64,' + item.b64_json;  // 行962-963
     } else if (item.url) {
       dataUri = item.url;  // 行965
     }

     const effectiveParentId = i === 0 ? parentNodeId : nodeIds[0];

     // 创建 node 对象 (行970-982)
     store.chains[chainId].nodes[nodeId] = {
       id: nodeId, parentId: effectiveParentId, prompt, size, quality,
       format: outputFormat, dataUri, revisedPrompt: item.revised_prompt,
       createdAt: now, isRef: hasRef, children: []
     };

     // 更新父节点 children
     if (effectiveParentId && store.chains[chainId].nodes[effectiveParentId]) {
       store.chains[chainId].nodes[effectiveParentId].children.push(nodeId);
     }

     nodeIds.push(nodeId);
     images.push({ nodeId, dataUri, revisedPrompt: item.revised_prompt });
     if (i === 0) currentParentNodeId = nodeId;
   });

4. 根节点设置 (行998-1000)
   store.chains[chainId].rootNodeId = nodeIds[0];

5. 保存 (行1006)
   const saved = saveChainStore(store);

6. 渲染 (行1009-1031)
   renderResult(images);
   showPreview(images[0].dataUri, images[0].nodeId);
   chainData = store.chains[chainId];
   renderTimeline();
   await loadChainsList();
   updateCompareForNode(images[0].nodeId);

---

## 5. node.dataUri 存储机制

### 存储策略 (行546-549, 386)
- localStorage: 仅存元数据 (chains结构, 不含dataUri)
- memoryImageStore: 内存存所有dataUri (页面刷新丢失)
- 原因: localStorage容量限制 ~5-10MB, 一张base64图片≈2-8MB

### getChainStore() - 恢复dataUri (行551-565)
  从localStorage读JSON -> 遍历nodes -> 若node.dataUri为空但memoryImageStore[nid]存在 -> node.dataUri = memoryImageStore[nid]

### saveChainStore() - 三步保存 (行567-592)
  Step1: 备份 dataUri -> memoryImageStore, node.dataUri=null
  Step2: localStorage.setItem(JSON.stringify(store))
  Step3: 恢复 node.dataUri = memoryImageStore[nid] (保持内存可用)

### dataUri 数据流
  API b64_json -> dataUri -> node.dataUri
    ↓ (行572)
    memoryImageStore[nodeId] = dataUri    // 内存持久化
    ↓ (行573)
    node.dataUri = null                   // store清理
    ↓ (行579)
    localStorage (元数据JSON)             // 永久存储
    ↓ (页面刷新)
    getChainStore() 恢复                  // 从memoryImageStore注入

---

## 6. 关键行号速查表

| 功能 | 行号 | 核心代码 |
|------|------|----------|
| referenceImageBase64赋值 | 645 | referenceImageBase64 = e.target.result |
| hasRef判断 | 878 | const hasRef = !!referenceImageBase64 |
| base64->Blob转换 | 887 | const refBlob = await fetch(referenceImageBase64).blob() |
| FormData: image | 889 | formData.append('image', refBlob, 'image.' + ext) |
| FormData: prompt | 890 | formData.append('prompt', prompt) |
| FormData: model | 891 | formData.append('model', MODEL) |
| FormData: n | 892 | formData.append('n', String(n)) |
| FormData: size | 893 | formData.append('size', size) |
| FormData: quality | 894 | formData.append('quality', quality) |
| FormData: response_format | 895 | if (...) formData.append('response_format','b64_json') |
| FormData: 动态格式 | 896 | formData.append(formatFieldName, outputFormat) |
| FormData: moderation | 897 | formData.append('moderation','low') |
| fetch /images/edits | 899-903 | POST + Authorization头 |
| JSON payload构建 | 906-915 | 纯对象赋值 |
| fetch /images/generations | 917-924 | POST + JSON Content-Type |
| response.json() | 935 | const data = await response.json() |
| nodeId生成 | 958 | node_ + timestamp + random |
| dataUri构建(b64) | 961-963 | data: + mime + ;base64, + b64_json |
| dataUri构建(url) | 965 | dataUri = item.url |
| node对象创建 | 970-982 | 11个属性 |
| isRef标记 | 980 | isRef: hasRef |
| 父节点children更新 | 985-988 | push nodeId |
| saveChainStore调用 | 1006 | 保存到内存+localStorage |
| getChainStore恢复 | 556-560 | 从memoryImageStore注入 |
| saveChainStore备份 | 571-575 | dataUri -> memoryImageStore |
| saveChainStore清理 | 573 | node.dataUri = null |
| saveChainStore恢复 | 586-590 | 从memory重新注入 |

---

分析文档生成完毕。
