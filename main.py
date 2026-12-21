    brown_pixels = cv2.countNonZero(brown_mask)
    total_pixels = image.shape[0] * image.shape[1]

    yellow_percent = round(yellow_pixels / total_pixels * 100, 2)
    brown_percent = round(brown_pixels / total_pixels * 100, 2)

    report = (
        f"Yellow area detected: {yellow_percent}%. "
        f"Brown area detected: {brown_percent}%. "
        "These are visual observations, not a confirmed diagnosis."
    )

    annotated = image.copy()

    contours, _ = cv2.findContours(
        yellow_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    cv2.drawContours(annotated, contours, -1, (0, 255, 255), 2)

    contours, _ = cv2.findContours(
        brown_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    cv2.drawContours(annotated, contours, -1, (42, 42, 165), 2)

    success, encoded = cv2.imencode(".jpg", annotated)
    if not success:
        raise HTTPException(status_code=500, detail="Could not process image")

    image_base64 = base64.b64encode(encoded.tobytes()).decode("utf-8")

    return {
        "report": report,
        "yellow_percent": yellow_percent,
        "brown_percent": brown_percent,
        "image": image_base64
    }


@app.post("/api/plant-scan")
async def plant_scan(file: UploadFile = File(...)):
    contents = await file.read()

    if len(contents) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be under 8 MB")

    return await run_in_threadpool(process_plant_image, contents)


# ---------------- HOME PAGE ----------------

@app.get("/", response_class=HTMLResponse)
