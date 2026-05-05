# AI Image Studio 参考图 generations-only 实现计划

## 目标

修改 `F:/workspace/image-generater/ai-image-studio.html`：

- 带参考图时不再调用 `/images/edits`。
- 带参考图时直接调用 `/images/generations`。
- `image` 字段先使用数组格式：`image: [dataUri]`。
- 如果数组格式请求失败，自动重试字符串格式：`image: dataUri`。
- 无参考图的文生图逻辑保持不变。

## 关键文件

- 修改：`F:/workspace/image-generater/ai-image-studio.html`
- 验证参考：浏览器直接打开 `F:/workspace/image-generater/ai-image-studio.html`

## 当前代码位置

`generateImage()` 中参考图分支位于约第 917-976 行：

- 当前先构建 `FormData`
- 请求 `${getApiBase()}/images/edits`
- 失败后 fallback 到 `${getApiBase()}/images/generations`

需要将整个参考图分支替换为 generations-only。

## 实施步骤

### 1. 修改注释与 preset 说明

文件：`F:/workspace/image-generater/ai-image-studio.html`

将 API_PRESETS 上方注释从 edits 相关说明改为 generations 相关说明：

```js
// API Presets — reference images are sent through /images/generations with an image field.
```

保留现有 preset 中的 `editsFallback` 字段也可以，避免大范围删除；但新逻辑不再使用它。

### 2. 替换参考图请求分支

文件：`F:/workspace/image-generater/ai-image-studio.html`

在 `generateImage()` 内，找到：

```js
if (hasRef) {
    // Reference image: use /images/edits with FormData
    ...
} else {
```

替换为：

```js
if (hasRef) {
    // Reference image: always use /images/generations with image field.
    // Try DMXAPI/Yunwu-style image array first, then fallback to string format.
    const refImages = Array.isArray(referenceImageBase64) ? referenceImageBase64 : [referenceImageBase64];
    const basePayload = {
        model: getModel(),
        prompt,
        n,
        size,
        quality,
        moderation: 'low',
    };
    if (shouldSendResponseFormat()) basePayload.response_format = 'b64_json';
    basePayload[formatFieldName] = outputFormat;

    const headers = {
        'Authorization': `Bearer ${apiKey}`,
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    };

    response = await fetch(`${getApiBase()}/images/generations`, {
        method: 'POST',
        headers,
        body: JSON.stringify({
            ...basePayload,
            image: refImages,
        }),
    });

    if (!response.ok && refImages.length === 1) {
        // Some OpenAI-compatible providers expect image as a single string instead of an array.
        response = await fetch(`${getApiBase()}/images/generations`, {
            method: 'POST',
            headers,
            body: JSON.stringify({
                ...basePayload,
                image: refImages[0],
            }),
        });
    }
} else {
```

### 3. 删除不再需要的 Blob/FormData 局部变量

替换后，参考图分支不再需要：

- `dataURItoBlob(refImages[0])`
- `ext`
- `filename`
- `new FormData()`
- `formData.append(...)`
- `editsFailed`
- `${getApiBase()}/images/edits`

`dataURItoBlob()` 函数仍可保留，因为它可能未来仍有用途；本次不做无关清理。

### 4. 验证代码文本

读取修改后的相关片段，确认：

- `generateImage()` 的 `hasRef` 分支里没有 `/images/edits`
- `hasRef` 分支第一次请求 `/images/generations` 且 `image: refImages`
- 失败后第二次请求 `/images/generations` 且 `image: refImages[0]`
- 无参考图分支仍调用 `/images/generations`

### 5. 浏览器测试

直接打开 `F:/workspace/image-generater/ai-image-studio.html`，使用：

- Provider：自定义
- Base URL：`https://twofishai.com/v1`
- API Key：用户提供的 key
- 参考图：`F:\claudecodeworkspace\image\111.png`

测试步骤：

1. 选择“自定义”。
2. 填入 base URL。
3. 填入 API key。
4. 上传参考图。
5. 输入一个简单 prompt，例如：`根据参考图生成一张风格更电影感的图片`。
6. 点击 Generate。
7. 打开浏览器网络请求，确认没有 `/images/edits` 请求。
8. 确认 `/images/generations` 请求至少一次；如果数组格式失败，应出现第二次 generations 请求。

## 成功标准

- 代码里参考图生成路径不再调用 `/images/edits`。
- 文生图仍可调用 `/images/generations`。
- 图生图先用 `image: [dataUri]`，失败后自动用 `image: dataUri`。
- UI 能展示返回图片或显示 provider 返回的明确错误。
