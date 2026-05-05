content = '''# 图生图（带参考图）完整代码流程分析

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
  processRefFile 核心:
    reader.onload = (e) => {
      referenceImageBase64 = e.target.result  // data URI赋值
    }
    reader.readAsDataURL(file)  // 返回格式: data:image/png;base64,...

### 路径 B: 拖放 (行410-417)
drop事件 → processRefFile(file)

### 路径 C: 使用已有图片
useAsReference (行665): referenceImageBase64 = currentPreviewData
useAsReferenceFor (行673): 从 memoryImageStore 或 chain.nodes 读取

### hasRef 判断 (行878)
const hasRef = !!referenceImageBase64

---

## 2. FormData 构建 (行882-897)

if (hasRef) {
  const formData = new FormData();
  
  // base64转Blob
  const refBlob = await (await fetch(referenceImageBase64)).blob();
  const ext = outputFormat === 'jpeg' ? 'jpg' : outputFormat;
  formData.append('image', refBlob, `image.${ext}`);
  
  // 文本字段
  formData.append('prompt', prompt);
  formData.append('model', MODEL);      // 'gpt-image-2'
  formData.append('n', String(n));      // 1-4
  formData.append('size', size);        // '1024x1024'
  formData.append('quality', quality);  // 'high' etc.
  
  // 条件字段
  if (shouldSendResponseFormat()) 
    formData.append('response_format', 'b64_json');
  
  // 动态字段名
  formData.append(formatFieldName, outputFormat);  // output_format 或 format
  
  formData.append('moderation', 'low');
}

---

## 3. fetch 调用参数

图生图 (行899-903):
  URL: {API_BASE}/images/edits
  Headers: { Authorization: Bearer <key> }
  Body: formData (multipart/form-data)

文生图 (行917-924):
  URL: {API_BASE}/images/generations
  Headers: { Authorization, Content-Type: application/json }
  Body: JSON.stringify(payload)

---

## 4. 响应处理流程 (行935-1032)

1. 解析: const data = await response.json()
2. 链初始化: chainId生成, store准备 (行938-950)
3. 遍历 data.data (行957):
   - nodeId = `node_${timestamp}_${random}`
   - dataUri构建:
       if (item.b64_json) {
         mime = outputFormat === 'jpeg' ? 'image/jpeg' : outputFormat === 'webp' ? 'image/webp' : 'image/png';
         dataUri = `data:${mime};base64,${item.b64_json}`;  // 行962-963
       }
   - node对象 (行970-982): { id, parentId, prompt, size, quality, format, dataUri, revisedPrompt, createdAt, isRef, children }
   - 更新父节点children (行985-988)
   - 第一张图设置 currentParentNodeId (行994)
4. 根节点设置 (行998-1000)
5. saveChainStore(store) (行1006)
6. renderResult, showPreview, renderTimeline, loadChainsList, updateCompareForNode

---

## 5. node.dataUri 存储机制

策略: localStorage只存元数据, 图片存memoryImageStore

getChainStore (行551-565):
  从localStorage读JSON → 遍历nodes → 若node.dataUri为空但memoryImageStore[nid]存在 → node.dataUri = memoryImageStore[nid]

saveChainStore (行567-592):
  Step1: 备份 dataUri → memoryImageStore, node.dataUri=null
  Step2: localStorage.setItem(JSON.stringify(store))
  Step3: 恢复 node.dataUri = memoryImageStore[nid]

数据流:
  API b64_json → dataUri → node.dataUri → memoryImageStore备份 → localStorage(无图片)

---

## 6. 关键行号速查表

参考图:
  过程: 148, 410-417, 636-649, 651-663
  函数: 665-671(useAsReference), 673-694(useAsReferenceFor), 696-704(clearReference)
  使用: 878(hasRef), 887(refBlob转换)

FormData:
  884-897: 9个append调用

Fetch:
  899-903: /images/edits
  917-924: /images/generations

响应处理:
  935(response.json), 957-995(节点创建), 
  970-982(node对象), 1006(saveChainStore)

存储:
  386(memoryImageStore声明), 551-565(getChainStore), 
  567-592(saveChainStore), 1006(调用保存)

dataUri来源:
  963: b64_json转换, 965: url直接使用
'''

with open('REFERENCE_IMAGE_FLOW.md', 'w', encoding='utf-8') as f:
    f.write(content)
print('Document created')
