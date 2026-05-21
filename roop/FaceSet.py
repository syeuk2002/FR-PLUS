import numpy as np

class FaceSet:
    faces = []
    ref_images = []
    embedding_average = 'None'
    embeddings_backup = None

    def __init__(self):
        self.faces = []
        self.ref_images = []
        self.embeddings_backup = None

    def AverageEmbeddings(self):
        if len(self.faces) > 1 and self.embeddings_backup is None:
            self.embeddings_backup = self.faces[0].embedding.copy()
            embeddings = [face.embedding for face in self.faces]
            avg_embedding = np.mean(embeddings, axis=0)
            self.faces[0].embedding = avg_embedding
            # Use __dict__ to bypass setter error for normed_embedding
            self.faces[0].__dict__['normed_embedding'] = avg_embedding / np.linalg.norm(avg_embedding)
