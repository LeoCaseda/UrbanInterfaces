import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk
from shapely.geometry import box, Polygon

class ImageCanvasApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Drag and Drop with Multi-Image Intersection Detection")
        
        self.canvas = tk.Canvas(root, width=800, height=600, bg='white')
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.images = []

        load_button = tk.Button(root, text="Cargar Imagen", command=self.load_image)
        load_button.pack()

        self.drag_data = {"x": 0, "y": 0, "item": None}

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<B1-Motion>", self.on_drag)

    def load_image(self):
        image_path = filedialog.askopenfilename(filetypes=[("Image files", "*.jpg;*.png")])
        if image_path:
            pil_image = Image.open(image_path)
            pil_image = pil_image.resize((100, 100))
            tk_image = ImageTk.PhotoImage(pil_image)

            item_id = self.canvas.create_image(50, 50, image=tk_image, anchor=tk.NW)
            self.images.append({"id": item_id, "image": tk_image, "bbox": (50, 50, 150, 150)})

    def on_press(self, event):
        item = self.canvas.find_closest(event.x, event.y)
        if item:
            self.drag_data["item"] = item
            self.drag_data["x"] = event.x
            self.drag_data["y"] = event.y

    def on_release(self, event):
        self.drag_data["item"] = None
        self.drag_data["x"] = 0
        self.drag_data["y"] = 0
        self.update_bbox()

    def on_drag(self, event):
        if self.drag_data["item"]:
            dx = event.x - self.drag_data["x"]
            dy = event.y - self.drag_data["y"]
            self.canvas.move(self.drag_data["item"], dx, dy)
            self.drag_data["x"] = event.x
            self.drag_data["y"] = event.y

    def update_bbox(self):
        for img in self.images:
            bbox = self.canvas.bbox(img["id"])
            img["bbox"] = bbox
        self.check_intersections()

    def check_intersections(self):
        self.canvas.delete("intersection")

        all_intersections = []

        num_images = len(self.images)
        if num_images >= 2:
            for i in range(num_images):
                for j in range(i + 1, num_images):
                    bbox1 = self.images[i]["bbox"]
                    bbox2 = self.images[j]["bbox"]

                    rect1 = box(bbox1[0], bbox1[1], bbox1[2], bbox1[3])
                    rect2 = box(bbox2[0], bbox2[1], bbox2[2], bbox2[3])

                    if rect1.intersects(rect2):
                        intersection = rect1.intersection(rect2)
                        all_intersections.append({
                            "intersection": intersection,
                            "images": [self.images[i]["id"], self.images[j]["id"]]
                        })
                        self.draw_intersection(intersection, color="blue")

        if num_images >= 3:
            for i in range(num_images):
                for j in range(i + 1, num_images):
                    for k in range(j + 1, num_images):
                        bbox1 = self.images[i]["bbox"]
                        bbox2 = self.images[j]["bbox"]
                        bbox3 = self.images[k]["bbox"]

                        rect1 = box(bbox1[0], bbox1[1], bbox1[2], bbox1[3])
                        rect2 = box(bbox2[0], bbox2[1], bbox2[2], bbox2[3])
                        rect3 = box(bbox3[0], bbox3[1], bbox3[2], bbox3[3])

                        intersection = rect1.intersection(rect2).intersection(rect3)
                        if not intersection.is_empty:
                            all_intersections.append({
                                "intersection": intersection,
                                "images": [self.images[i]["id"], self.images[j]["id"], self.images[k]["id"]]
                            })
                            self.draw_intersection(intersection, color="green")

        if num_images >= 4:
            bbox1 = self.images[0]["bbox"]
            bbox2 = self.images[1]["bbox"]
            bbox3 = self.images[2]["bbox"]
            bbox4 = self.images[3]["bbox"]

            rect1 = box(bbox1[0], bbox1[1], bbox1[2], bbox1[3])
            rect2 = box(bbox2[0], bbox2[1], bbox2[2], bbox2[3])
            rect3 = box(bbox3[0], bbox3[1], bbox3[2], bbox3[3])
            rect4 = box(bbox4[0], bbox4[1], bbox4[2], bbox4[3])

            intersection = rect1.intersection(rect2).intersection(rect3).intersection(rect4)
            if not intersection.is_empty:
                all_intersections.append({
                    "intersection": intersection,
                    "images": [self.images[0]["id"], self.images[1]["id"], self.images[2]["id"], self.images[3]["id"]]
                })
                self.draw_intersection(intersection, color="red")

        # Imprimir las intersecciones y las imágenes asociadas
        for inter in all_intersections:
            print(f"Intersección: {inter['intersection']}, Imágenes involucradas: {inter['images']}")

    def draw_intersection(self, intersection, color):
        if isinstance(intersection, Polygon):
            x, y = intersection.exterior.coords.xy
            points = list(zip(x, y))
            flattened_points = [coord for point in points for coord in point]
            self.canvas.create_polygon(flattened_points, outline=color, fill='', tags="intersection")


root = tk.Tk()
app = ImageCanvasApp(root)
root.mainloop()
